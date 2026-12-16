#!/usr/bin/env python3
"""Loads the tzi-OCTT test data into CitrineOS, and puts back what the tests change.

Run it once CitrineOS is up, and again before every test run: it creates what is missing and resets the
rest (CSMS_SETUP.md, steps 3-5 and 10; part 3 of 2.1/OPEN_QUESTIONS.md):

- a Location with the nine test stations, each with EVSE 1 and connector 1
- the Basic Auth password of the security profile 1 and 2 stations (BASIC_AUTH_CP_PASSWORD)
- the serial number of the security profile 3 stations: CitrineOS requires the CN of their client
  certificate (TLS_CLIENT_CERT) to equal it, or else the station ID
- no boot configuration (the next boot is Accepted) and no NetworkConfigurationPriority, which tests change
- the ID tokens with their statuses and groups, and the prepaid cards
- the energy-based tariff, on the connectors of the stations that docs/csms_setup.yaml gives it (block I)
- the QR code payment settings of the OCPP 2.1 stations (TC_C_131 - TC_C_133): CitrineOS reads the shared
  secret, ValidityTime and Length of the one-time passwords from the station's WebPaymentsCtrlr
- the device model variables that CitrineOS acts on but knows only from a station's reports, which the tests'
  stations do not send: SecurityCtrlr.OrganizationName of the OCPP 2.0.1 and 2.1 stations
  (CONFIGURED_CSR_ORGANIZATION), and PaymentCtrlr.ReceiptByCSMS and TariffCostCtrlr.Enabled[Tariff] of the OCPP
  2.1 stations

The stations, ID tokens and tariff come from docs/csms_setup.yaml, which every CSMS under test is provisioned from,
with the settings of pytest.ini and the environment applied, as for the tests (csms_setup.py). Run it with the virtual
environment of tzi-OCTT: .venv/bin/python adapters/citrineos/provision.py
"""

import argparse
import os
import re
import sys
import time

from cryptography import x509
from cryptography.x509.oid import NameOID

from citrineos_api import REPO_ROOT, CitrineError, CitrineOS, Hasura, now_iso, test_settings

sys.path.insert(0, str(REPO_ROOT))
from csms_setup import setup_data  # noqa: E402  (the repository root: docs/csms_setup.yaml with the settings applied)

LOCATION_NAME = 'tzi-OCTT test site'
TARIFF_ID = 'TZI-OCTT-ENERGY'
PASSWORD_PATTERN = re.compile(r'[a-zA-Z0-9*\-_=:+|@.]{16,40}')
# The one-time passwords of the QR code test cases: QR_CODE_VALIDITY_TIME and QR_CODE_TOTP_LENGTH in
# 2.1/payment.py (the prerequisites of TC_C_131: ValidityTime 30, Length 8).
QR_CODE_VALIDITY_TIME = 30
QR_CODE_TOTP_LENGTH = 8


def main():
    parser = argparse.ArgumentParser(description='Loads the tzi-OCTT test data into CitrineOS.')
    parser.add_argument('--citrineos', default='http://localhost:8080')
    parser.add_argument('--hasura', default='http://localhost:8090/v1/graphql')
    parser.add_argument('--hasura-admin-secret', default=os.environ.get('HASURA_ADMIN_SECRET'))
    parser.add_argument('--tenant-id', type=int, default=1)
    parser.add_argument('--wait', type=int, default=180, help='seconds to wait for CitrineOS and Hasura')
    args = parser.parse_args()

    settings = test_settings()
    password = settings['BASIC_AUTH_CP_PASSWORD']
    if not PASSWORD_PATTERN.fullmatch(password):
        sys.exit(f'BASIC_AUTH_CP_PASSWORD has {len(password)} characters. CitrineOS stores only passwords of '
                 f'16 to 40 characters from [a-zA-Z0-9*-_=:+|@.], and A00.FR.205 requires at least 16: set '
                 f'BASIC_AUTH_CP_PASSWORD to such a password, here and for the tests.')

    provisioner = Provisioner(CitrineOS(args.citrineos, args.tenant_id),
                              Hasura(args.hasura, args.hasura_admin_secret), settings, setup_data(settings))
    provisioner.wait_until_up(args.wait)
    provisioner.run()


class Provisioner:
    def __init__(self, citrine, hasura, settings, data):
        self.citrine = citrine
        self.hasura = hasura
        self.settings = settings
        self.data = data
        self.tenant_id = citrine.tenant_id
        if len(data['tariffs']) != 1:
            sys.exit(f'docs/csms_setup.yaml has {len(data["tariffs"])} tariffs; provision.py loads one')
        self.tariff_data = data['tariffs'][0]

    def wait_until_up(self, seconds):
        deadline = time.monotonic() + seconds
        while True:
            try:
                self.citrine.message_routes()
                self.hasura.query('{ Tenants(limit: 1) { id } }')
                return
            except CitrineError as error:
                if time.monotonic() > deadline:
                    sys.exit(f'CitrineOS or Hasura is not up: {error}')
                time.sleep(3)

    def run(self):
        location_id = self.location()
        tariff_id = self.tariff()
        tariff_stations = self.tariff_data['stations']
        serial_number = client_certificate_cn(REPO_ROOT / self.settings['TLS_CLIENT_CERT'])
        for entry in self.data['stations']:
            station, security_profile, ocpp = entry['id'], entry['security_profile'], entry['ocpp']
            # The client certificate's CN, which CitrineOS accepts only as the station's serial number or ID: for
            # the security profile 3 stations, and for the profile 2 stations that tests upgrade to profile 3 with
            # the same certificate (TC_A_19, 1.6 TC_083).
            station_id = self.station(station, location_id, serial_number if security_profile >= 2 else None)
            self.connector(station_id, tariff_id if station in tariff_stations else None)
            ended = self.reset_station(station, station_id, security_profile)
            if ocpp in ('2.0.1', '2.1'):
                self.device_model(station, ocpp21=ocpp == '2.1')
            if ocpp == '2.1':
                self.web_payments(station)
            print(f'station {station:<12} security profile {security_profile}'
                  + (f', serial number {serial_number}' if security_profile >= 2 else '')
                  + (f'; ended {ended} transaction{"s" if ended != 1 else ""} that earlier runs left active' if ended else ''))
        for token in self.tokens():
            print(f'token   {token}')
        print(f'tariff  {TARIFF_ID}, {self.tariff_data["price_per_kwh"]} {self.tariff_data["currency"]} per kWh, on the '
              f'connectors of {", ".join(tariff_stations)}; Basic Auth password set')

    # Location, stations, EVSEs, connectors

    def location(self):
        rows = self._select('Locations', {'name': {'_eq': LOCATION_NAME}})
        if rows:
            return rows[0]['id']
        return self._insert('Locations', {
            'name': LOCATION_NAME, 'address': 'Test street 1', 'city': 'Test city', 'postalCode': '1000 AA',
            'state': 'NH', 'country': 'NL', 'timeZone': 'UTC',
            'coordinates': {'type': 'Point', 'coordinates': [4.9, 52.37]},
        })

    def station(self, station, location_id, serial_number):
        rows = self._select('ChargingStations', {'ocppConnectionName': {'_eq': station}},
                            'id chargePointSerialNumber locationId')
        values = {'locationId': location_id}
        if serial_number is not None:
            values['chargePointSerialNumber'] = serial_number
        if not rows:
            return self._insert('ChargingStations', dict(values, ocppConnectionName=station))
        row = rows[0]
        if any(row.get(name) != value for name, value in values.items()):
            self._update('ChargingStations', row['id'], values)
        return row['id']

    def connector(self, station_id, tariff_id):
        evse_number = int(self.settings['CONFIGURED_EVSE_ID'])
        connector_number = int(self.settings['CONFIGURED_CONNECTOR_ID'])
        evses = self._select('Evses', {'stationId': {'_eq': station_id}, 'evseTypeId': {'_eq': evse_number}})
        evse_id = evses[0]['id'] if evses else self._insert('Evses', {
            'stationId': station_id, 'evseTypeId': evse_number})
        connectors = self._select('Connectors', {'stationId': {'_eq': station_id}, 'evseId': {'_eq': evse_id}},
                                  'id tariffId')
        if not connectors:
            # connectorId is the station-wide number of OCPP 1.6, evseTypeConnectorId the number within the
            # EVSE of OCPP 2.x: the test stations have one EVSE with one connector, so both are the same.
            self._insert('Connectors', {
                'stationId': station_id, 'evseId': evse_id, 'connectorId': connector_number,
                'evseTypeConnectorId': connector_number, 'type': self.settings['CONFIGURED_CONNECTOR_TYPE'],
                'tariffId': tariff_id})
        elif connectors[0]['tariffId'] != tariff_id:
            self._update('Connectors', connectors[0]['id'], {'tariffId': tariff_id})

    def reset_station(self, station, station_id, security_profile):
        """Puts back what tests change: device-model values that a station reported or a test set (the
        network configuration priority and the message limits), the boot configuration, and the password.
        The password is a device-model variable too, so it is set last. Ends the transactions that an earlier
        run left active on the station: CitrineOS counts them against their idTag, and answers a start with
        that idTag ConcurrentTx. The tests end their transactions themselves; these are left from runs before
        that, or from a run that stopped halfway. Returns how many it ended."""
        ended = self.hasura.query(
            'mutation ($station: Int!, $tenant: Int!, $now: timestamptz!) { update_Transactions(where: '
            '{stationId: {_eq: $station}, tenantId: {_eq: $tenant}, isActive: {_eq: true}}, '
            '_set: {isActive: false, updatedAt: $now}) { affected_rows } }',
            {'station': station_id, 'tenant': self.tenant_id, 'now': now_iso()})['update_Transactions']['affected_rows']
        for component, variable in (('OCPPCommCtrlr', 'NetworkConfigurationPriority'),
                                    ('DeviceDataCtrlr', 'ItemsPerMessage'), ('DeviceDataCtrlr', 'BytesPerMessage'),
                                    ('MonitoringCtrlr', 'ItemsPerMessage'), ('MonitoringCtrlr', 'BytesPerMessage')):
            status, body = self.citrine.call('DELETE', '/commands/stationVariables', {
                'tenantId': self.tenant_id, 'ocppConnectionName': station,
                'component_name': component, 'variable_name': variable})
            self._check(status, body, f'reset {component}.{variable} of {station}')
        status, body = self.citrine.call('DELETE', '/commands/bootConfig',
                                         {'tenantId': self.tenant_id, 'ocppConnectionName': station})
        self._check(status, body, f'reset the boot configuration of {station}', allow=(404,))
        if security_profile in (1, 2):
            status, body = self.citrine.call(
                'POST', '/commands/setStationPassword', {'tenantId': self.tenant_id},
                {'ocppConnectionName': station, 'password': self.settings['BASIC_AUTH_CP_PASSWORD'],
                 'setOnCharger': True})
            self._check(status, body, f'store the password of {station}')
        return ended

    def web_payments(self, station):
        """What CitrineOS needs to validate the one-time password of a QR code URL (C25): the shared secret
        and the ValidityTime and Length of the station's WebPaymentsCtrlr, in its copy of the device model."""
        self._store_variable(station, 'WebPaymentsCtrlr', 'SharedSecret', self.settings['QR_CODE_SHARED_SECRET'],
                             mutability='WriteOnly')
        self._store_variable(station, 'WebPaymentsCtrlr', 'ValidityTime', str(QR_CODE_VALIDITY_TIME))
        self._store_variable(station, 'WebPaymentsCtrlr', 'Length', str(QR_CODE_TOTP_LENGTH))

    def device_model(self, station, ocpp21):
        """Variables of the station that CitrineOS acts on, in its copy of the device model. It knows them only
        from a station's reports, which the tests' stations do not send:
        - SecurityCtrlr.OrganizationName: CitrineOS signs a Charging Station certificate only when the O of the CSR
          equals it; use cases A02 and A03 have it set as prerequisite (TC_A_11, TC_A_13, TC_A_14, TC_A_111);
        - PaymentCtrlr.ReceiptByCSMS (OCPP 2.1): CitrineOS gives a receiptUrl only when it is true (C21.FR.03,
          TC_C_118);
        - TariffCostCtrlr.Enabled[Tariff] (OCPP 2.1): CitrineOS puts a driver's tariff in the AuthorizeResponse only
          when it is true (TC_I_109)."""
        self._store_variable(station, 'SecurityCtrlr', 'OrganizationName', self.settings['CONFIGURED_CSR_ORGANIZATION'])
        if ocpp21:
            self._store_variable(station, 'PaymentCtrlr', 'ReceiptByCSMS', 'true')
            self._store_variable(station, 'TariffCostCtrlr', 'Enabled', 'true', instance='Tariff')

    def _store_variable(self, station, component, variable, value, instance=None, mutability='ReadWrite'):
        """Stores a variable in CitrineOS's copy of the station's device model, without sending it to the
        station."""
        status, body = self.citrine.call(
            'PUT', '/commands/provisionStationVariables',
            {'tenantId': self.tenant_id, 'ocppConnectionName': station, 'setOnCharger': False},
            {'component': {'name': component},
             'variable': {'name': variable, **({'instance': instance} if instance else {})},
             'variableAttribute': [{'type': 'Actual', 'value': value, 'mutability': mutability}]})
        name = f'{component}.{variable}' + (f'[{instance}]' if instance else '')
        self._check(status, body, f'store {name} of {station}')

    # ID tokens and tariff

    def tokens(self):
        """The ID tokens of docs/csms_setup.yaml. The group tokens come first, since a token refers to the
        Authorization of its group. A prepaid card is Accepted with its credit as prepaid balance: CitrineOS answers
        NoCredit itself for a card without credit (C17.FR.02)."""
        tokens = self.data['id_tokens']
        groups = {token['group'] for token in tokens if token['group']}
        specs = [
            # idToken, type, status, group, prepaid balance
            (token['id_token'], token['type'],
             'Accepted' if token['prepaid_credit'] is not None else token['status'], token['group'],
             None if token['prepaid_credit'] is None else token['prepaid_credit']['amount'])
            for token in sorted(tokens, key=lambda token: token['id_token'] not in groups)
        ]
        ids = {}
        done = []
        for id_token, token_type, token_status, group_token, balance in specs:
            values = {'idTokenType': token_type, 'status': token_status,
                      'groupAuthorizationId': ids[group_token] if group_token else None, 'tariffId': None,
                      'isPrepaid': balance is not None, 'prepaidBalance': balance}
            # CitrineOS refuses an OCPP 1.6 idTag that more than one Authorization has: one row per value.
            rows = self._select('Authorizations', {'idToken': {'_eq': id_token}})
            if rows:
                for row in rows[1:]:
                    self._delete('Authorizations', row['id'])
                self._update('Authorizations', rows[0]['id'], values)
                ids[id_token] = rows[0]['id']
            else:
                ids[id_token] = self._insert('Authorizations', dict(values, idToken=id_token))
            done.append(f'{id_token} ({token_type}) {token_status}'
                        + (f', group {group_token}' if group_token else '')
                        + (f', prepaid {balance}' if balance is not None else ''))
        return done

    def tariff(self):
        rows = self._select('Tariffs', {'tariffId': {'_eq': TARIFF_ID}})
        tariff = {'currency': self.tariff_data['currency'], 'pricePerKwh': self.tariff_data['price_per_kwh'],
                  'tariffId': TARIFF_ID}
        if rows:
            tariff['id'] = rows[0]['id']
        status, body = self.citrine.call('PUT', '/commands/tariff', {'tenantId': self.tenant_id}, tariff)
        self._check(status, body, 'store the tariff')
        return body['id']

    # Hasura helpers: CitrineOS sets tenantId, createdAt and updatedAt itself; so does its Operator UI.

    def _select(self, table, where, fields='id'):
        where = dict(where, tenantId={'_eq': self.tenant_id})
        return self.hasura.query(f'query ($where: {table}_bool_exp!) {{ {table}(where: $where) {{ {fields} }} }}',
                                 {'where': where})[table]

    def _insert(self, table, values):
        now = now_iso()
        values = dict(values, tenantId=self.tenant_id, createdAt=now, updatedAt=now)
        data = self.hasura.query(
            f'mutation ($object: {table}_insert_input!) {{ insert_{table}_one(object: $object) {{ id }} }}',
            {'object': values})
        return data[f'insert_{table}_one']['id']

    def _update(self, table, row_id, values):
        self.hasura.query(
            f'mutation ($id: Int!, $set: {table}_set_input!) '
            f'{{ update_{table}_by_pk(pk_columns: {{id: $id}}, _set: $set) {{ id }} }}',
            {'id': row_id, 'set': dict(values, updatedAt=now_iso())})

    def _delete(self, table, row_id):
        self.hasura.query(f'mutation ($id: Int!) {{ delete_{table}_by_pk(id: $id) {{ id }} }}', {'id': row_id})

    @staticmethod
    def _check(status, body, what, allow=()):
        if status in allow:
            return
        if status >= 400 or (isinstance(body, dict) and body.get('success') is False):
            sys.exit(f'CitrineOS did not {what}: HTTP {status} {body}')


def client_certificate_cn(path):
    certificate = x509.load_pem_x509_certificate(path.read_bytes())
    return certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value


if __name__ == '__main__':
    main()
