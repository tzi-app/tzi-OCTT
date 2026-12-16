#!/usr/bin/env python3
"""Loads the tzi-OCTT test data into EVtivity CSMS, and puts back what the tests change.

Run it once EVtivity is up, and again before every test run: it creates what is missing and resets the rest
(CSMS_SETUP.md, steps 3-5 and 10), through EVtivity's operator REST API only:

- the nine test stations, accepted, each with its OCPP version and security profile, and the Basic Auth password
  of the security profile 1 and 2 stations (BASIC_AUTH_CP_PASSWORD)
- the client certificate of the tests (TLS_CLIENT_CERT) as the certificate of the stations that connect with
  security profile 3: those of profile 3, and those of profile 2 that tests upgrade to profile 3. EVtivity trusts a
  client certificate only from a station that accepted it in a CertificateSignedRequest from EVtivity. So such a
  station connects once with profile 1 here, and EVtivity sends it the certificate through the operator API.
- no open sessions on the test stations: a run that was stopped halfway leaves them (EVtivity ends them as an
  operator does for an offline station)
- the ID tokens with their statuses, and the prepaid cards, all of a test driver (EVtivity stops a session that no
  driver, guest or roaming partner pays for: "Anonymous session ... stopping"). EVtivity has no token groups, so the
  group tokens are plain tokens here, and the tokens carry no group
- the energy-based tariff (block I): a pricing group of EVtivity with that one tariff, assigned to the stations that
  docs/csms_setup.yaml gives it, and the tariff's currency as EVtivity's company currency
- Plug and Charge (ISO 15118, CSMS_SETUP.md step 6): EVtivity is the contract certificate provisioning service
  itself, with a contract CA of its own (pnc.provider local, M01, M02). It trusts the tests' V2G root for contract
  certificates (TC_C_52) and their OEM roots for the EVs' provisioning certificates, with the OEM sub-CA, which an
  ISO 15118-2 request does not carry. It has a contract for the PCID of the tests' EV (TZIOCTTPCID000001) with the
  test driver for each of the tests' eMAIDs (CONFIGURED_PRIORITIZED_EMAIDS: an EV of ISO 15118-20 asks for them one
  by one, TC_M_100), and may ask the tests' OCSP responders on localhost. Its contract CA has V2G roots of its own,
  one for ISO 15118-2 and one for ISO 15118-20, which sign the stations' V2G certificates: this writes them to
  .runtime/evtivity_v2g_root.pem and .runtime/evtivity_v2g20_root.pem, the CONFIGURED_V2G_ROOT_CERT (TC_A_12) and
  CONFIGURED_V2G20_ROOT_CERT (TC_A_112) of evtivity.env.
- the settings: the registration policy approval-required, under which a station that is not yet approved boots
  Pending, and no messages of EVtivity's own on the stations' displays (stationMessage.enabled), which the tests
  would get unasked. EVtivity's OCPP server reads settings again after a minute, so after a change this waits one.

The stations, ID tokens and tariff come from docs/csms_setup.yaml, which every CSMS under test is provisioned from,
with the settings of pytest.ini and the environment applied, as for the tests (csms_setup.py). Run it with the virtual
environment of tzi-OCTT: .venv/bin/python adapters/evtivity/provision.py
"""

import argparse
import asyncio
import base64
import json
import re
import sys
import time
import uuid

import websockets
from cryptography import x509

from evtivity_api import DEFAULT_EMAIL, DEFAULT_PASSWORD, REPO_ROOT, Evtivity, EvtivityError, test_settings

sys.path.insert(0, str(REPO_ROOT))
from csms_setup import setup_data  # noqa: E402  (the repository root: docs/csms_setup.yaml with the settings applied)

PROTOCOLS = {'1.6': 'ocpp1.6', '2.0.1': 'ocpp2.0.1', '2.1': 'ocpp2.1'}

# The BootNotificationRequest of a station that connects while provisioning: the model and vendor of the tests'
# stations, since EVtivity keeps what a station reported.
BOOT = {
    '1.6': {'chargePointVendor': 'tzi.app', 'chargePointModel': 'CP Model 1.0'},
    '2.0.1': {'reason': 'PowerUp', 'chargingStation': {'model': 'CP Model 1.0', 'vendorName': 'tzi.app'}},
    '2.1': {'reason': 'PowerUp', 'chargingStation': {'model': 'CP Model 1.0', 'vendorName': 'tzi.app'}},
}

# The driver whose cards the test tokens are.
DRIVER = {'firstName': 'tzi-OCTT', 'lastName': 'Test Driver', 'email': 'tzi-octt@evtivity.local'}

# Settings of EVtivity for the tests, and how long its OCPP server keeps a setting it read (OCPP_SETTINGS_CACHE_TTL_MS).
SETTINGS = {'ocpp.registrationPolicy': 'approval-required', 'stationMessage.enabled': False}
SETTINGS_CACHE_SECONDS = 60

# Plug and Charge: the PUT /pnc/settings body. The eMAIDs of EVtivity's contracts start like the tests' eMAIDs
# (EMAID_ID_TOKEN, NLTZIC00000001): country NL, provider TZI. The OCSP responders of the tests are on localhost.
PNC_SETTINGS = {'enabled': True, 'provider': 'local', 'localEmaidCountry': 'NL', 'localEmaidProviderId': 'TZI',
                'ocspAllowedPrivateHosts': ['localhost']}
# (certificate type, file in certs/): the CA certificates EVtivity is to trust, which it takes as the type says
PNC_ROOTS = [
    ('V2GRootCertificate', 'certs/v2g_root_ca.pem'),
    ('V2GRootCertificate', 'certs/v2g_root_ca_20.pem'),
    ('OEMRootCertificate', 'certs/oem_root_ca.pem'),
    ('OEMRootCertificate', 'certs/oem_sub_ca.pem'),
    ('OEMRootCertificate', 'certs/oem_root_ca_20.pem'),
]
# Where the V2G roots of EVtivity's contract CA go, by ISO 15118 schema (CONFIGURED_V2G_ROOT_CERT and
# CONFIGURED_V2G20_ROOT_CERT in evtivity.env)
V2G_ROOT_FILES = {2: 'adapters/evtivity/.runtime/evtivity_v2g_root.pem',
                  20: 'adapters/evtivity/.runtime/evtivity_v2g20_root.pem'}
# The CN of the tests' OEM provisioning certificates (certs/oem_provisioning.pem, oem_provisioning_20.pem)
PCID = 'TZIOCTTPCID000001'

# The pricing group that holds the tariff of docs/csms_setup.yaml (block I), and the name of that tariff
TARIFF_GROUP = 'tzi-OCTT tariff'
TARIFF_NAME = 'tzi-OCTT energy'

EXPIRED_AT = '2020-01-01T00:00:00.000Z'


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--evtivity', default='http://localhost:7102', help='the EVtivity REST API')
    parser.add_argument('--email', default=DEFAULT_EMAIL, help='an EVtivity operator account')
    parser.add_argument('--password', default=DEFAULT_PASSWORD, help='its password')
    args = parser.parse_args()
    api = Evtivity(args.evtivity, args.email, args.password)
    settings = test_settings()
    try:
        Provisioner(api, settings, setup_data(settings)).run()
    except EvtivityError as error:
        sys.exit(f'provision.py: {error}')


class Provisioner:
    def __init__(self, api, settings, data):
        self.api = api
        self.settings = settings
        self.data = data
        if len(data['tariffs']) != 1:
            raise EvtivityError(f'docs/csms_setup.yaml has {len(data["tariffs"])} tariffs; provision.py loads one')
        self.tariff_data = data['tariffs'][0]

    def run(self):
        changed = self.evtivity_settings()
        for station in self.data['stations']:
            self.station(station['id'], station['ocpp'], station['security_profile'])
        self.tariff()
        driver_id = self.driver()
        changed = self.plug_and_charge(driver_id) or changed
        for token in self.data['id_tokens']:
            if token['status'] == 'Invalid':
                # Unknown to EVtivity, so that it answers Invalid
                self.remove_token(token['id_token'])
                continue
            credit = token['prepaid_credit']
            self.token(token['id_token'], token['type'], token['status'],
                       None if credit is None else round(credit['amount'] * 100), driver_id)
        if changed:
            print(f'Waiting {SETTINGS_CACHE_SECONDS} s for EVtivity\'s OCPP server to read the changed settings')
            time.sleep(SETTINGS_CACHE_SECONDS)
        print('EVtivity is provisioned for tzi-OCTT.')

    def evtivity_settings(self):
        current = self.api.checked('GET', '/settings')
        changed = False
        # The prices of the tariff and the credit of the prepaid cards are in the tariff's currency
        for key, value in dict(SETTINGS, **{'company.currency': self.tariff_data['currency']}).items():
            if current.get(key) != value:
                self.api.checked('PUT', f'/settings/{key}', {'value': value})
                print(f'setting {key}: {current.get(key)!r} -> {value!r}')
                changed = True
        return changed

    def plug_and_charge(self, driver_id):
        current = self.api.checked('GET', '/pnc/settings')
        wanted = {'pnc.enabled': PNC_SETTINGS['enabled'], 'pnc.provider': PNC_SETTINGS['provider'],
                  'pnc.local.emaidCountry': PNC_SETTINGS['localEmaidCountry'],
                  'pnc.local.emaidProviderId': PNC_SETTINGS['localEmaidProviderId'],
                  'pnc.ocsp.allowedPrivateHosts': PNC_SETTINGS['ocspAllowedPrivateHosts']}
        changed = any(current.get(key) != value for key, value in wanted.items())
        if changed:
            self.api.checked('PUT', '/pnc/settings', PNC_SETTINGS)
            print(f'Plug and Charge settings: {PNC_SETTINGS}')
        if not self.api.checked('GET', '/pnc/settings/local-ca').get('configured'):
            self.api.checked('POST', '/pnc/settings/local-ca')
            print('Plug and Charge: contract CA created')
        for certificate_type, path in PNC_ROOTS:
            pem = (REPO_ROOT / path).read_text()
            subject = x509.load_pem_x509_certificate(pem.encode()).subject.rfc4514_string()
            answer = self.api.checked('GET', '/pnc/ca-certificates',
                                      query={'certificateType': certificate_type, 'limit': 100})
            if not any(_same_name(row.get('subject'), subject) for row in answer.get('data', [])):
                self.api.checked('POST', '/pnc/ca-certificates', {'certificateType': certificate_type,
                                                                  'certificate': pem})
                print(f'Plug and Charge: {path} installed as {certificate_type}')
        ca = self.api.checked('GET', '/pnc/settings/local-ca')
        for schema, path in V2G_ROOT_FILES.items():
            roots = [row['certificate'] for row in ca.get('certificates', [])
                     if row.get('schema') == schema and row.get('role') == 'cpsRoot']
            if not roots:
                raise EvtivityError(f'EVtivity\'s contract CA has no V2G root (cpsRoot) of schema {schema}')
            (REPO_ROOT / path).parent.mkdir(parents=True, exist_ok=True)
            (REPO_ROOT / path).write_text(roots[0].strip() + '\n')
        contracts = self.api.checked('GET', f'/drivers/{driver_id}/pnc-contracts')
        rows = contracts.get('data', contracts) if isinstance(contracts, dict) else contracts
        have = sum(1 for row in rows or [] if row.get('pcid') == PCID and row.get('status', 'active') == 'active')
        for _ in range(len(self.settings['CONFIGURED_PRIORITIZED_EMAIDS'].split(',')) - have):
            self.api.checked('POST', f'/drivers/{driver_id}/pnc-contracts', {'pcid': PCID})
            print(f'Plug and Charge: contract for PCID {PCID}')
        return changed

    def tariff(self):
        """The tariff of docs/csms_setup.yaml: the default tariff of a pricing group of its own, with a price per kWh
        and no other price, assigned to the stations that the file gives it. EVtivity takes a station's pricing
        group before its default one; the test driver has none of its own (TC_I_109 gives it one for the time of
        the test)."""
        groups = [group for group in self.api.checked('GET', '/pricing-groups', query={'limit': 100})
                  .get('data', []) if group.get('name') == TARIFF_GROUP]
        if groups:
            group_id = groups[0]['id']
        else:
            group = self.api.checked('POST', '/pricing-groups', {
                'name': TARIFF_GROUP, 'description': 'The tariff of the tzi-OCTT tests (docs/csms_setup.yaml)'})
            group_id = group.get('data', group)['id']
            print(f'pricing group {TARIFF_GROUP}: created')
        prices = {'pricePerKwh': str(self.tariff_data['price_per_kwh']), 'pricePerMinute': None,
                  'pricePerSession': None, 'idleFeePricePerMinute': None, 'reservationFeePerMinute': None,
                  'taxRate': None, 'restrictions': None}
        answer = self.api.checked('GET', f'/pricing-groups/{group_id}/tariffs')
        rows = answer.get('data', []) if isinstance(answer, dict) else answer
        if rows:
            tariff = next((row for row in rows if row.get('isDefault')), rows[0])
            self.api.checked('PATCH', f'/pricing-groups/{group_id}/tariffs/{tariff["id"]}',
                             dict(prices, name=TARIFF_NAME, isActive=True, isDefault=True))
            for row in rows:
                if row is not tariff:
                    self.api.checked('DELETE', f'/pricing-groups/{group_id}/tariffs/{row["id"]}')
        else:
            self.api.checked('POST', f'/pricing-groups/{group_id}/tariffs', {
                'name': TARIFF_NAME, 'pricePerKwh': prices['pricePerKwh'], 'isDefault': True})
        for station_id in self.tariff_data['stations']:
            self.api.checked('POST', f'/stations/{self.api.station_db_id(station_id)}/pricing-groups',
                             {'pricingGroupId': group_id})
        print(f'tariff {prices["pricePerKwh"]} {self.tariff_data["currency"]} per kWh: '
              f'{", ".join(self.tariff_data["stations"])}')

    def driver(self):
        answer = self.api.checked('GET', '/drivers', query={'search': DRIVER['email'], 'limit': 100})
        for row in answer.get('data', []):
            if row.get('email') == DRIVER['email']:
                return row['id']
        created = self.api.checked('POST', '/drivers', DRIVER)
        print(f'driver {DRIVER["email"]}: created')
        return created['id']

    def station(self, station_id, version, profile):
        """Creates the station, or resets what the tests change: its security profile, its password, and an
        onboarding status other than accepted."""
        password = self.settings['BASIC_AUTH_CP_PASSWORD'] if profile < 3 else None
        row = self.api.station(station_id)
        if row is None:
            body = {'stationId': station_id, 'ocppProtocol': PROTOCOLS[version], 'securityProfile': profile}
            if password:
                body['password'] = password
            self.api.checked('POST', '/stations', body)
            row = self.api.station(station_id)
            print(f'{station_id}: created (OCPP {version}, security profile {profile})')
        elif row.get('ocppProtocol') != PROTOCOLS[version]:
            raise EvtivityError(f'{station_id} has OCPP protocol {row.get("ocppProtocol")} in EVtivity, '
                                f'not {PROTOCOLS[version]}: delete the station and run this again')
        else:
            body = {'securityProfile': profile}
            if password:
                body['password'] = password
            self.api.checked('PATCH', f'/stations/{row["id"]}', body)
        status = row.get('onboardingStatus')
        if status == 'blocked':
            self.api.checked('POST', f'/stations/{row["id"]}/unblock')
            status = 'pending'
        if status == 'pending':
            self.api.checked('POST', f'/stations/{row["id"]}/approve')
            print(f'{station_id}: approved')
        if profile >= 2:
            self.client_certificate(station_id, version, profile, row['id'])
        self.end_sessions(station_id, row['id'])

    def end_sessions(self, station_id, db_id):
        for status in ('active', 'idling'):
            answer = self.api.checked('GET', f'/stations/{db_id}/sessions', query={'status': status, 'limit': 100})
            for session in answer.get('data', []):
                self.api.checked('POST', f'/sessions/{session["id"]}/end')
                print(f'{station_id}: ended the open session {session.get("transactionId") or session["id"]}')

    def client_certificate(self, station_id, version, profile, db_id):
        """Makes TLS_CLIENT_CERT the station's certificate in EVtivity, unless it is already."""
        path = self.settings['TLS_CLIENT_CERT']
        pem = (REPO_ROOT / path).read_text()
        serial = x509.load_pem_x509_certificate(pem.encode()).serial_number
        if self.has_certificate(db_id, serial):
            return
        self.api.checked('PATCH', f'/stations/{db_id}',
                         {'securityProfile': 1, 'password': self.settings['BASIC_AUTH_CP_PASSWORD']})
        try:
            payload = {'certificateChain': pem}
            if version != '1.6':
                payload['certificateType'] = 'ChargingStationCertificate'
            asyncio.run(self.receive_certificate(station_id, version, payload))
            deadline = time.monotonic() + 10
            while not self.has_certificate(db_id, serial):
                if time.monotonic() > deadline:
                    raise EvtivityError(f'{station_id}: EVtivity did not store the client certificate')
                time.sleep(0.25)
        finally:
            self.api.checked('PATCH', f'/stations/{db_id}', {'securityProfile': profile})
        print(f'{station_id}: {path} registered as its certificate')

    def has_certificate(self, db_id, serial):
        answer = self.api.checked('GET', f'/stations/{db_id}/certificates', query={'limit': 100})
        for row in answer.get('data', []):
            digits = re.sub('[^0-9A-Fa-f]', '', row.get('serialNumber') or '')
            if (row.get('certificateType') == 'ChargingStationCertificate' and row.get('status') == 'active'
                    and digits and int(digits, 16) == serial):
                return True
        return False

    async def receive_certificate(self, station_id, version, payload):
        """Connects as the station with security profile 1, boots, and has EVtivity send it the certificate in a
        CertificateSignedRequest, which it accepts. Other requests of EVtivity get a CALLERROR."""
        address = self.settings.get('CSMS_ADDRESS_SP1') or 'ws://localhost:7103'
        credentials = base64.b64encode(f'{station_id}:{self.settings["BASIC_AUTH_CP_PASSWORD"]}'.encode()).decode()
        async with websockets.connect(f'{address}/{station_id}', subprotocols=[PROTOCOLS[version]],
                                      extra_headers={'Authorization': f'Basic {credentials}'}) as ws:
            boot_id = str(uuid.uuid4())
            await ws.send(json.dumps([2, boot_id, 'BootNotification', BOOT[version]]))
            booted = asyncio.get_running_loop().create_future()
            sent = None
            deadline = time.monotonic() + 60
            while sent is None or not sent.done():
                if time.monotonic() > deadline:
                    raise EvtivityError(f'{station_id}: no CertificateSigned from EVtivity within 60 s')
                try:
                    message = json.loads(await asyncio.wait_for(ws.recv(), 0.2))
                except asyncio.TimeoutError:
                    message = None
                if message and message[0] == 2:
                    _, message_id, action, _ = message
                    if action == 'CertificateSigned':
                        answer = [3, message_id, {'status': 'Accepted'}]
                    else:
                        answer = [4, message_id, 'NotImplemented', f'{action} is not answered while provisioning', {}]
                    await ws.send(json.dumps(answer))
                elif message and message[1] == boot_id and not booted.done():
                    booted.set_result(message)
                if booted.done() and sent is None:
                    sent = asyncio.get_running_loop().run_in_executor(
                        None, self.api.command, version, 'CertificateSigned', station_id, payload)
            status, answer = sent.result()
            if status != 200 or (answer.get('response') or {}).get('status') != 'Accepted':
                raise EvtivityError(f'{station_id}: CertificateSigned through EVtivity answered HTTP {status}',
                                    status, answer)

    def tokens_named(self, id_token):
        answer = self.api.checked('GET', '/tokens', query={'search': id_token, 'limit': 100})
        return [row for row in answer.get('data', []) if row.get('idToken') == id_token]

    def token(self, id_token, token_type, status, prepaid_cents, driver_id):
        """Creates or updates the driver's token, so that EVtivity answers it with this status: Blocked for an
        inactive token, Expired for one past its expiresAt, and for a prepaid card (prepaid_cents not None, its
        credit in cents of the company currency) NoCredit when it has none (C17.FR.02), or else a transaction limit
        of its credit (C17.FR.03)."""
        rows = [row for row in self.tokens_named(id_token) if row.get('tokenType') == token_type]
        if not rows:
            self.api.checked('POST', '/tokens', {'idToken': id_token, 'tokenType': token_type, 'driverId': driver_id})
            rows = [row for row in self.tokens_named(id_token) if row.get('tokenType') == token_type]
            print(f'token {id_token} ({token_type}): created')
        row = rows[0]
        body = {'isActive': status != 'Blocked', 'expiresAt': EXPIRED_AT if status == 'Expired' else None,
                'driverId': driver_id}
        if row.get('prepaidBalanceCents') != prepaid_cents:
            # EVtivity changes a balance only from the one the operator saw.
            body['prepaidBalanceCents'] = prepaid_cents
            body['expectedPrepaidBalanceCents'] = row.get('prepaidBalanceCents')
        self.api.checked('PATCH', f'/tokens/{row["id"]}', body)

    def remove_token(self, id_token):
        for row in self.tokens_named(id_token):
            self.api.checked('DELETE', f'/tokens/{row["id"]}')
            print(f'token {id_token}: deleted')


def _same_name(listed, subject):
    """Whether EVtivity's subject of a CA certificate is this RFC 4514 subject, whatever the order and spacing."""
    def parts(name):
        return sorted(part.strip() for part in re.split(r'[,\n/]', name or '') if '=' in part)
    return parts(listed) == parts(subject)


if __name__ == '__main__':
    main()
