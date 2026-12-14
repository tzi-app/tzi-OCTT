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
  driver, guest or roaming partner pays for: "Anonymous session ... stopping")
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

Settings come from pytest.ini and the environment, as for the tests. Run it with the virtual environment of
tzi-OCTT: .venv/bin/python adapters/evtivity/provision.py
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

# (setting with the station ID, OCPP version, security profile)
STATIONS = [
    ('CP201_SP1', '2.0.1', 1), ('CP201_SP2', '2.0.1', 2), ('CP201_SP3', '2.0.1', 3),
    ('CP16_SP1', '1.6', 1), ('CP16_SP2', '1.6', 2), ('CP16_SP3', '1.6', 3),
    ('CP21_SP1', '2.1', 1), ('CP21_SP2', '2.1', 2), ('CP21_SP3', '2.1', 3),
]
PROTOCOLS = {'1.6': 'ocpp1.6', '2.0.1': 'ocpp2.0.1', '2.1': 'ocpp2.1'}

# The BootNotificationRequest of a station that connects while provisioning: the model and vendor of the tests'
# stations, since EVtivity keeps what a station reported.
BOOT = {
    '1.6': {'chargePointVendor': 'tzi.app', 'chargePointModel': 'CP Model 1.0'},
    '2.0.1': {'reason': 'PowerUp', 'chargingStation': {'model': 'CP Model 1.0', 'vendorName': 'tzi.app'}},
    '2.1': {'reason': 'PowerUp', 'chargingStation': {'model': 'CP Model 1.0', 'vendorName': 'tzi.app'}},
}

# (setting with the idToken, setting with its type or a type, status). EVtivity answers Blocked for an inactive
# token, Expired for one past its expiresAt, NoCredit for a prepaid one without credit, and Invalid for one it does
# not know. It has no token groups: GROUP001 and MASTERPASS01 are plain tokens here.
TOKENS = [
    ('VALID_ID_TOKEN', 'VALID_ID_TOKEN_TYPE', 'Accepted'),
    ('VALID_ID_TOKEN_2', 'VALID_ID_TOKEN_TYPE_2', 'Accepted'),
    ('VALID_IDTOKEN_IDTOKEN', 'VALID_IDTOKEN_TYPE', 'Accepted'),
    ('BLOCKED_ID_TOKEN', 'BLOCKED_ID_TOKEN_TYPE', 'Blocked'),
    ('EXPIRED_ID_TOKEN', 'EXPIRED_ID_TOKEN_TYPE', 'Expired'),
    ('MASTERPASS_ID_TOKEN', 'MASTERPASS_ID_TOKEN_TYPE', 'Accepted'),
    ('GROUP_ID', 'Central', 'Accepted'),
    (None, 'Central', 'Accepted', 'MASTERPASS01'),
    ('EMAID_ID_TOKEN', 'EMAID_ID_TOKEN_TYPE', 'Accepted'),
    ('PREPAID_ID_TOKEN', 'PREPAID_ID_TOKEN_TYPE', 'Prepaid'),
    ('PREPAID_NO_CREDIT_ID_TOKEN', 'PREPAID_NO_CREDIT_ID_TOKEN_TYPE', 'NoCredit'),
]
# Unknown to the CSMS, so that it answers Invalid.
UNKNOWN_TOKENS = ['INVALID_ID_TOKEN']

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

# The credit of the prepaid card, in cents of EVtivity's currency (C17.FR.03: transactionLimit.maxCost).
PREPAID_CREDIT_CENTS = 10000
EXPIRED_AT = '2020-01-01T00:00:00.000Z'


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--evtivity', default='http://localhost:7102', help='the EVtivity REST API')
    parser.add_argument('--email', default=DEFAULT_EMAIL, help='an EVtivity operator account')
    parser.add_argument('--password', default=DEFAULT_PASSWORD, help='its password')
    args = parser.parse_args()
    api = Evtivity(args.evtivity, args.email, args.password)
    try:
        Provisioner(api, test_settings()).run()
    except EvtivityError as error:
        sys.exit(f'provision.py: {error}')


class Provisioner:
    def __init__(self, api, settings):
        self.api = api
        self.settings = settings

    def run(self):
        changed = self.evtivity_settings()
        for setting, version, profile in STATIONS:
            self.station(self.settings[setting], version, profile)
        driver_id = self.driver()
        changed = self.plug_and_charge(driver_id) or changed
        for entry in TOKENS:
            setting, type_setting, status = entry[:3]
            id_token = entry[3] if setting is None else self.settings[setting]
            self.token(id_token, self.settings.get(type_setting, type_setting), status, driver_id)
        for setting in UNKNOWN_TOKENS:
            self.remove_token(self.settings[setting])
        if changed:
            print(f'Waiting {SETTINGS_CACHE_SECONDS} s for EVtivity\'s OCPP server to read the changed settings')
            time.sleep(SETTINGS_CACHE_SECONDS)
        print('EVtivity is provisioned for tzi-OCTT.')

    def evtivity_settings(self):
        current = self.api.checked('GET', '/settings')
        changed = False
        for key, value in SETTINGS.items():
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

    def token(self, id_token, token_type, status, driver_id):
        """Creates or updates the driver's token, so that EVtivity answers it with this status."""
        rows = [row for row in self.tokens_named(id_token) if row.get('tokenType') == token_type]
        if not rows:
            self.api.checked('POST', '/tokens', {'idToken': id_token, 'tokenType': token_type, 'driverId': driver_id})
            rows = [row for row in self.tokens_named(id_token) if row.get('tokenType') == token_type]
            print(f'token {id_token} ({token_type}): created')
        row = rows[0]
        body = {'isActive': status != 'Blocked', 'expiresAt': EXPIRED_AT if status == 'Expired' else None,
                'driverId': driver_id}
        balance = {'Prepaid': PREPAID_CREDIT_CENTS, 'NoCredit': 0}.get(status)
        if row.get('prepaidBalanceCents') != balance:
            # EVtivity changes a balance only from the one the operator saw.
            body['prepaidBalanceCents'] = balance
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
