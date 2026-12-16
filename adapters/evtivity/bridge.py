#!/usr/bin/env python3
"""Serves the trigger API of the tzi-OCTT tests on top of EVtivity CSMS.

The tzi-OCTT tests make the CSMS send its requests through an HTTP trigger API (CSMS_SETUP.md, step 7, and
part 2 of 2.1/OPEN_QUESTIONS.md). EVtivity has no such API, but its operator REST API does the same things. This
bridge serves the trigger API and turns each call into the matching EVtivity call:

    POST /api/octt/2.0.1/CP201_SP1/call/Reset        {"type": "OnIdle"}
      -> POST /v1/ocpp/commands/v21/Reset             {"stationId": "CP201_SP1", "type": "OnIdle"}

EVtivity answers once the station has answered, with the station's response, and the bridge returns that response.

The bridge only performs the Manual Action of a test, as an operator of EVtivity would. It never does the work of
the CSMS: every OCPP message the station receives comes from EVtivity. A trigger that EVtivity cannot perform is
answered 501 with the reason, so that the test fails at once instead of timing out. EVtivity keeps a request for a
station that is not connected and sends it when the station connects again (HTTP 202): the bridge answers that with
409, and the request may then reach the station in a later test.

Usage: python adapters/evtivity/bridge.py [--port 5201] [--evtivity http://localhost:7102]
"""

import argparse
import json
import logging
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from evtivity_api import DEFAULT_EMAIL, DEFAULT_PASSWORD, REPO_ROOT, Evtivity, EvtivityError, test_settings

sys.path.insert(0, str(REPO_ROOT))
from csms_setup import setup_data  # noqa: E402  (the repository root: docs/csms_setup.yaml with the settings applied)

log = logging.getLogger('bridge')

# Control endpoints that send one OCPP request type with the body as its payload.
MESSAGE_CONTROLS = {
    'trigger-message': 'TriggerMessage',
    'get-variables': 'GetVariables',
    'set-variables': 'SetVariables',
    'clear-variable-monitoring': 'ClearVariableMonitoring',
}

UNSUPPORTED = {
    'set-network-configuration':
        'EVtivity sets the NetworkConfiguration variables of a station only within its own security profile '
        'upgrade; it has no operation that sets a network profile through the device model (B09)',
    'set-transaction-limit':
        'EVtivity has no operation that sets a limit for the ongoing or next transaction of a station (E16); it '
        'sends transactionLimit only for prepaid cards and ad hoc payments',
    'update-dynamic-schedule':
        'EVtivity sends an UpdateDynamicScheduleRequest only when an operator sends one; it does not update a '
        'Dynamic charging profile at intervals (K28)',
}

# EVtivity's log server for station uploads: the file-receiver of its Docker Compose file (HTTP Basic
# Authentication evtivity/evtivity), as this machine reaches it.
LOG_SERVER = {'http': 'http://evtivity:evtivity@localhost:7112/upload/',
              'https': 'https://evtivity:evtivity@localhost:7113/upload/'}

# The pricing group that holds a driver tariff of the tests (TC_I_109).
DRIVER_TARIFF_GROUP = 'tzi-OCTT driver tariff'


class TriggerError(Exception):
    """A trigger the bridge answers with an error status."""

    def __init__(self, status, message, body=None):
        super().__init__(message)
        self.status = status
        self.body = body


class Bridge:
    def __init__(self, api, settings):
        self.api = api
        self.settings = settings
        # The master pass group of docs/csms_setup.yaml. EVtivity has no token groups, so it does not answer it for
        # the master pass idToken (TC_C_47 - TC_C_49).
        self.master_pass_group = setup_data(settings)['master_pass_group']

    def handle(self, path, body):
        """Performs the trigger of this path and returns the JSON body of the answer."""
        parts = path.strip('/').split('/')
        if parts[:2] != ['api', 'octt'] or len(parts) < 3:
            raise TriggerError(404, f'No trigger at {path}')
        if parts[2:] == ['set-basic-auth-password']:
            return self.set_basic_auth_password(body['station_id'], body['password'])
        if parts[2:] == ['create-token']:
            return self.create_token(body['token_id'], body['status'])
        if parts[2:] == ['2.1', 'qr-code-payment']:
            return self.qr_code_payment(body['qrUrl'])
        if parts[2:] == ['2.1', 'driver-tariff']:
            return self.driver_tariff(body['idToken']['idToken'], body['tariff'])
        version = parts[2]
        if version not in ('1.6', '2.0.1', '2.1') or len(parts) < 4:
            raise TriggerError(404, f'No trigger at {path}')
        if version == '2.1' and len(parts) == 4 and parts[3] in UNSUPPORTED:
            raise TriggerError(501, f'{parts[3]}: {UNSUPPORTED[parts[3]]}')
        station_id, rest = parts[3], parts[4:]
        if version == '1.6' and rest == ['change-configuration'] and body.get('key') == 'AuthorizationKey':
            # EVtivity sets station passwords only through its credentials routes (its command API refuses
            # AuthorizationKey): it generates the password and sends it hex encoded (1.6 TC_073).
            return self.control(version, station_id, 'update-basic-auth-password', {})
        if version == '1.6' and rest == ['change-configuration'] and body.get('key') == 'SecurityProfile':
            # EVtivity records a new security profile only from its own upgrade: ChangeConfiguration
            # SecurityProfile, then a Hard reset (1.6 TC_083).
            return self.station_call('PATCH', station_id, '', {'securityProfile': int(body['value'])})
        if version == '1.6' and len(rest) == 1:
            return self.command(version, station_id, _camel_case(rest[0]), body)
        if version != '1.6' and len(rest) == 2 and rest[0] == 'call':
            return self.command(version, station_id, rest[1], body)
        if version != '1.6' and len(rest) == 1:
            return self.control(version, station_id, rest[0], body)
        raise TriggerError(404, f'No trigger at {path}')

    def control(self, version, station_id, control, body):
        if control in MESSAGE_CONTROLS:
            return self.command(version, station_id, MESSAGE_CONTROLS[control], body)
        if control in UNSUPPORTED:
            raise TriggerError(501, f'{control}: {UNSUPPORTED[control]}')
        if control == 'update-basic-auth-password':
            # EVtivity generates the password, sends it (SetVariables SecurityCtrlr.BasicAuthPassword) and keeps
            # it once the station has accepted it. A station that rejects it has answered too: EVtivity tells that
            # with HTTP 502 and the code STATION_SECURITY_CHANGE_REJECTED.
            try:
                return self.station_call('POST', station_id, '/rotate-credentials')
            except TriggerError as error:
                if isinstance(error.body, dict) and error.body.get('code') == 'STATION_SECURITY_CHANGE_REJECTED':
                    return {'status': 'Rejected', 'evtivity': error.body}
                raise
        if control == 'set-pending-boot':
            return self.set_pending_boot(station_id, body['pending'])
        if control == 'set-security-profile':
            return self.station_call('PATCH', station_id, '', {'securityProfile': body['security_profile']})
        if control == 'delete-certificate':
            return self.delete_certificate(version, station_id, body['certificateType'])
        if control == 'kiosk-payment-authorized':
            # The payment terminal reports the authorized payment; EVtivity sends RequestStartTransaction with the
            # pspRef as a DirectPayment idToken, and the amount as transactionLimit.maxCost (C24).
            return self.ad_hoc_payment(station_id, body['evseId'], body['pspRef'], body.get('cardLast4Digits'),
                                       round(body['authorizationAmount'] * 100))
        if control == 'provide-charging-profiles':
            # A setting of all stations, which EVtivity's OCPP server reads again after at most a minute.
            return self.api.checked('PUT', '/settings/smartCharging.iso15118Enabled', {'value': body['enabled']})
        if control == 'get-log':
            return self.command(version, station_id, 'GetLog', {
                'logType': body['logType'], 'requestId': body['requestId'],
                'log': {'remoteLocation': LOG_SERVER[body['scheme']]}})
        if control == 'set-master-pass-group-id':
            return self.command(version, station_id, 'SetVariables', {'setVariableData': [{
                'component': {'name': 'AuthCtrlr'}, 'variable': {'name': 'MasterPassGroupId'},
                'attributeValue': self.master_pass_group}]})
        raise TriggerError(404, f'No trigger {control}')

    def command(self, version, station_id, action, payload):
        """Has EVtivity send the request and returns the station's response."""
        status, answer = self.api.command(version, action, station_id, payload)
        if status == 200 and isinstance(answer, dict) and 'response' in answer:
            return answer['response']
        if status == 202:
            raise TriggerError(409, f'{station_id} is not connected to EVtivity, which keeps {action} for its next '
                                    'connection', answer)
        if status == 502 and isinstance(answer, dict) and str(answer.get('error', '')).startswith('CALLERROR '):
            # The station answered with a CALLERROR, which EVtivity reports as a failed command: the station has
            # answered all the same.
            return {'callError': answer['error']}
        raise TriggerError(502 if status < 400 else status, f'EVtivity answered {action} with HTTP {status}', answer)

    def station_call(self, method, station_id, path, body=None):
        status, answer = self.api.call(method, f'/stations/{self.api.station_db_id(station_id)}{path}', body)
        if status >= 300:
            raise TriggerError(status, f'EVtivity answered {method} /stations/:id{path} with HTTP {status}', answer)
        return answer if answer is not None else {}

    def set_pending_boot(self, station_id, pending):
        row = self.api.station(station_id)
        if row is None:
            raise TriggerError(404, f'EVtivity has no station {station_id}')
        if not pending:
            if row.get('onboardingStatus') == 'pending':
                # EVtivity also asks a connected station to boot again (TriggerMessage BootNotification).
                return self.station_call('POST', station_id, '/approve')
            return {'onboardingStatus': row.get('onboardingStatus')}
        if row.get('onboardingStatus') == 'pending':
            return {'onboardingStatus': 'pending'}
        raise TriggerError(501, 'EVtivity answers BootNotification Pending only for a station that waits for '
                                'approval, and an operator cannot move an accepted station back to that (its '
                                'onboarding moves are approve, reject and unblock)')

    def delete_certificate(self, version, station_id, certificate_type):
        """The operator looks the certificate up on the station (GetInstalledCertificateIds) and deletes it."""
        installed = self.command(version, station_id, 'GetInstalledCertificateIds',
                                 {'certificateType': [certificate_type]})
        chains = (installed or {}).get('certificateHashDataChain') or []
        if not chains:
            raise TriggerError(409, f'{station_id} reports no installed {certificate_type} certificate', installed)
        return self.command(version, station_id, 'DeleteCertificate',
                            {'certificateHashData': chains[0]['certificateHashData']})

    def ad_hoc_payment(self, station_id, evse_id, psp_ref, last_digits, max_cost_cents):
        payload = {'stationId': station_id, 'evseId': evse_id, 'pspRef': psp_ref}
        if last_digits:
            payload['cardLast4Digits'] = last_digits
        if max_cost_cents is not None:
            payload['maxCostCents'] = max_cost_cents
        return self.api.checked('POST', '/ad-hoc-payments', payload)

    def qr_code_payment(self, url):
        """The EV driver opens the URL: EVtivity's driver portal checks its one-time password (C25.FR.07 - 09). For
        a valid one the driver pays, and the payment service provider reports the payment to EVtivity, which then
        starts the transaction. An invalid URL is answered too."""
        answer = self.api.checked('POST', '/portal/guest/qr/validate', {'url': url})
        result = answer.get('data', answer) if isinstance(answer, dict) else {}
        if not result.get('valid'):
            return {'valid': False, 'reason': result.get('reason')}
        return self.ad_hoc_payment(result['stationId'], result['evseId'], f'tzi-octt-{uuid.uuid4().hex[:20]}',
                                   None, None)

    def driver_tariff(self, id_token, tariff):
        """Gives the driver of the token a tariff (I08), as a pricing group of EVtivity assigned to the driver, or
        takes it away (tariff null)."""
        rows = [row for row in self.api.checked('GET', '/tokens', query={'search': id_token, 'limit': 100})
                .get('data', []) if row.get('idToken') == id_token]
        driver_id = next((row.get('driverId') for row in rows if row.get('driverId')), None)
        if driver_id is None:
            raise TriggerError(409, f'EVtivity has no driver for the idToken {id_token}')
        groups = [group for group in self.api.checked('GET', '/pricing-groups', query={'limit': 100})
                  .get('data', []) if group.get('name') == DRIVER_TARIFF_GROUP]
        for group in groups:
            self.api.call('DELETE', f'/drivers/{driver_id}/pricing-groups/{group["id"]}')
            self.api.checked('DELETE', f'/pricing-groups/{group["id"]}')
        if tariff is None:
            return {}
        group = self.api.checked('POST', '/pricing-groups', {
            'name': DRIVER_TARIFF_GROUP, 'description': f'The tariff of the tests for {id_token}'})
        group = group.get('data', group)
        self.api.checked('POST', f'/pricing-groups/{group["id"]}/tariffs', {
            'name': f'tzi-OCTT {tariff.get("tariffId", "tariff")}', 'isDefault': True, **_evtivity_tariff(tariff)})
        self.api.checked('POST', f'/drivers/{driver_id}/pricing-groups', {'pricingGroupId': group['id']})
        return {'pricingGroupId': group['id']}

    def set_basic_auth_password(self, station_id, password):
        # Stored for the station's next connections; EVtivity would send it to a connected station.
        return self.station_call('POST', station_id, '/credentials', {'password': password})

    def create_token(self, id_token, status):
        answer = self.api.checked('GET', '/tokens', query={'search': id_token, 'limit': 100})
        rows = [row for row in answer.get('data', []) if row.get('idToken') == id_token]
        if not rows:
            self.api.checked('POST', '/tokens', {'idToken': id_token, 'tokenType': 'Central'})
            return self.create_token(id_token, status)
        body = {'isActive': status != 'Blocked',
                'expiresAt': '2020-01-01T00:00:00.000Z' if status == 'Expired' else None}
        for row in rows:
            self.api.checked('PATCH', f'/tokens/{row["id"]}', body)
        return {'idToken': id_token, 'status': status}


def _evtivity_tariff(tariff):
    """The prices of an OCPP 2.1 TariffType in the fields of an EVtivity tariff."""
    def first(part, field):
        prices = (tariff.get(part) or {}).get('prices') or []
        return None if not prices or prices[0].get(field) is None else str(prices[0][field])
    fields = {'pricePerKwh': first('energy', 'priceKwh'), 'pricePerMinute': first('chargingTime', 'priceMinute'),
              'idleFeePricePerMinute': first('idleTime', 'priceMinute'),
              'pricePerSession': first('fixedFee', 'priceFixed')}
    taxes = (tariff.get('energy') or {}).get('taxRates') or []
    if taxes:
        fields['taxRate'] = str(taxes[0]['tax'] / 100)
    return {name: value for name, value in fields.items() if value is not None}


def _camel_case(kebab):
    return ''.join(word.capitalize() for word in kebab.split('-'))


def _short(value, limit=300):
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= limit else text[:limit] + '...'


class Handler(BaseHTTPRequestHandler):
    bridge = None

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length) if length else b''
        try:
            body = json.loads(raw) if raw.strip() else {}
        except ValueError:
            self.answer(400, {'error': 'The body is not JSON'})
            return
        started = time.monotonic()
        log.info('-> %s %s', self.path, _short(body))
        try:
            result = self.bridge.handle(self.path, body)
            status = 200
        except TriggerError as error:
            status, result = error.status, {'error': str(error), 'evtivity': error.body}
        except EvtivityError as error:
            status, result = 502, {'error': str(error), 'evtivity': error.body}
        except (KeyError, TypeError) as error:
            status, result = 400, {'error': f'The body lacks a field: {error}'}
        log.info('<- %s %d in %.1f s: %s', self.path, status, time.monotonic() - started, _short(result))
        self.answer(status, result)

    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--port', type=int, default=5201, help='the port of the trigger API (CSMS_TRIGGER_ADDRESS)')
    parser.add_argument('--evtivity', default='http://localhost:7102', help='the EVtivity REST API')
    parser.add_argument('--email', default=DEFAULT_EMAIL, help='an EVtivity operator account')
    parser.add_argument('--password', default=DEFAULT_PASSWORD, help='its password')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    api = Evtivity(args.evtivity, args.email, args.password)
    api.sign_in()
    Handler.bridge = Bridge(api, test_settings())
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    log.info('Trigger API at http://127.0.0.1:%d, EVtivity at %s', args.port, args.evtivity)
    server.serve_forever()


if __name__ == '__main__':
    main()
