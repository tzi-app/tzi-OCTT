#!/usr/bin/env python3
"""Serves the trigger API of the tzi-OCTT tests on top of CitrineOS.

The tzi-OCTT tests make the CSMS send its requests through an HTTP trigger API (CSMS_SETUP.md, step 7, and
part 2 of 2.1/OPEN_QUESTIONS.md). CitrineOS has no such API, but its operator REST API does the same
things. This bridge serves the trigger API and turns each call into the matching CitrineOS call:

    POST /api/octt/2.0.1/CP201_SP1/call/Reset                       {"type": "OnIdle"}
      -> POST /ocpp/2.0.1/configuration/reset?identifier=CP201_SP1&callbackUrl=<bridge>/_cb/<token>

CitrineOS answers as soon as it has sent the request, and POSTs the station's answer to the callback URL.
The bridge waits for that answer and returns it, as a CSMS with the trigger API does.

The bridge only performs the Manual Action of a test, as an operator of CitrineOS would. It never does the
work of the CSMS: every OCPP message the station receives comes from CitrineOS. A trigger that CitrineOS
cannot perform is answered 501 with the reason, so that the test fails at once instead of timing out.

Usage: python adapters/citrineos/bridge.py [--port 5101] [--citrineos http://localhost:8080] [...]
"""

import argparse
import json
import logging
import os
import re
import sys
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from citrineos_api import REPO_ROOT, CitrineError, CitrineOS, Hasura, now_iso, test_settings

sys.path.insert(0, str(REPO_ROOT))
from csms_setup import setup_data  # noqa: E402  (the repository root: docs/csms_setup.yaml with the settings applied)

log = logging.getLogger('bridge')

# Control endpoints that send one OCPP request type. CitrineOS splits GetVariables, SetVariables and
# ClearVariableMonitoring by the ItemsPerMessage the station reported, as the trigger API asks.
MESSAGE_CONTROLS = {
    'trigger-message': 'TriggerMessage',
    'get-variables': 'GetVariables',
    'set-variables': 'SetVariables',
    'clear-variable-monitoring': 'ClearVariableMonitoring',
}

# CitrineOS's WebSocket servers, as docker-compose.override.yml gives them to it: a list of {id, port, ...}
WEBSOCKET_SERVERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'websocket-servers.json')

UNSUPPORTED = {
    'set-security-profile':
        'CitrineOS cannot record a security profile for a station: it takes the profile from the WebSocket '
        'port the station connects to, and refuses lower profiles only through the network profiles that a '
        'SetNetworkProfile flow records',
    'set-network-configuration':
        'CitrineOS has no operation that sets a network configuration through the device model (B09)',
    'set-transaction-limit':
        'CitrineOS has no operation that configures a limit for the ongoing or next transaction (E16)',
    'provide-charging-profiles':
        'CitrineOS has no setting to answer NotifyEVChargingNeeds with NoChargingProfile (K18, K19)',
    'kiosk-payment-authorized': 'CitrineOS has no interface for a payment kiosk (C24)',
    'update-dynamic-schedule':
        'CitrineOS has no operation that sends UpdateDynamicSchedule periodically (K28, Q04)',
    'get-log':
        'CitrineOS has no log server of its own, so it cannot give a remoteLocation for the station to upload to',
}

PASSWORD_RULE = ('CitrineOS stores only Basic Auth passwords of 16 to 40 characters from [a-zA-Z0-9*-_=:+|@.], '
                 'and A00.FR.205 requires at least 16: set BASIC_AUTH_CP_PASSWORD to such a password')


class Waiters:
    """Station answers that CitrineOS POSTs to the callback URLs of the bridge, one token per trigger."""

    def __init__(self):
        self._condition = threading.Condition()
        self._answers = {}

    def open(self):
        token = uuid.uuid4().hex
        with self._condition:
            self._answers[token] = []
        return token

    def deliver(self, token, payload):
        with self._condition:
            if token not in self._answers:
                return False
            self._answers[token].append(payload)
            self._condition.notify_all()
            return True

    def wait(self, token, count, deadline):
        """The answers for token once there are count of them, or those there are at the deadline."""
        with self._condition:
            while len(self._answers[token]) < count:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._condition.wait(remaining)
            return list(self._answers[token])

    def close(self, token):
        with self._condition:
            self._answers.pop(token, None)


class Bridge:
    def __init__(self, citrine, hasura, callback_base, answer_timeout, settings):
        self.citrine = citrine
        self.hasura = hasura
        self.callback_base = callback_base.rstrip('/')
        self.answer_timeout = answer_timeout
        self.settings = settings
        # The group of the master pass idToken, as provision.py stores it
        self.master_pass_group = setup_data(settings)['master_pass_group']
        self.waiters = Waiters()
        self._routes = None
        self._routes_loaded = 0.0
        self._routes_lock = threading.Lock()

    @property
    def tenant_id(self):
        return self.citrine.tenant_id

    def dispatch(self, path, body):
        """Handles one trigger API call: returns (HTTP status, JSON body)."""
        match = re.fullmatch(r'/api/octt/(2\.0\.1|2\.1)/([^/]+)/call/([A-Za-z0-9]+)', path)
        if match:
            version, station, action = match.groups()
            return self.send_message(version, urllib.parse.unquote(station), action, body)
        match = re.fullmatch(r'/api/octt/1\.6/([^/]+)/([a-z0-9-]+)', path)
        if match:
            station, action = match.groups()
            return self.send_message('1.6', urllib.parse.unquote(station), _camel_case(action), body)
        if path == '/api/octt/set-basic-auth-password':
            return self.set_basic_auth_password(body)
        if path == '/api/octt/create-token':
            return self.create_token(body)
        if path == '/api/octt/2.1/driver-tariff':
            return self.set_driver_tariff(body)
        if path == '/api/octt/2.1/qr-code-payment':
            return self.qr_code_payment(body)
        match = re.fullmatch(r'/api/octt/(2\.0\.1|2\.1)/([^/]+)/([a-z-]+)', path)
        if match:
            version, station, endpoint = match.groups()
            return self.control(version, urllib.parse.unquote(station), endpoint, body)
        return 404, {'error': f'Not an endpoint of the trigger API: {path}'}

    def control(self, version, station, endpoint, body):
        if endpoint in MESSAGE_CONTROLS:
            return self.send_message(version, station, MESSAGE_CONTROLS[endpoint], body)
        if endpoint == 'update-basic-auth-password':
            return self.update_basic_auth_password(station)
        if endpoint == 'set-pending-boot':
            return self.set_pending_boot(station, body)
        if endpoint == 'delete-certificate' and version == '2.0.1':
            return self.delete_certificate(version, station, body)
        if endpoint == 'set-master-pass-group-id':
            return self.set_master_pass_group_id(version, station)
        if endpoint in UNSUPPORTED:
            return 501, {'error': UNSUPPORTED[endpoint]}
        return 404, {'error': f'Not an endpoint of the OCPP {version} trigger API: {endpoint}'}

    # OCPP messages

    def send_message(self, version, station, action, payload):
        """Makes CitrineOS send an OCPP request to the station and returns the station's answer."""
        path = self._route(version, action)
        if path is None:
            return 501, {'error': f'CitrineOS has no endpoint that sends {action} over OCPP {version}'}
        query = {'identifier': station, 'tenantId': self.tenant_id}
        if action == 'SetNetworkProfile':
            # CitrineOS records the network profile of a configuration slot, through which it refuses lower security
            # profiles after an upgrade, only when it is told which of its WebSocket servers the profile points to.
            server = _websocket_server_id(((payload or {}).get('connectionData') or {}).get('ocppCsmsUrl'))
            if server is not None:
                query['websocketServerConfigId'] = server
        return self._send_and_wait(f'{action} to {station}', path, query, payload)

    def _send_and_wait(self, what, path, query, payload):
        token = self.waiters.open()
        deadline = time.monotonic() + self.answer_timeout
        try:
            query = dict(query, callbackUrl=self._callback_url(token))
            status, body = self.citrine.call('POST', path, query, payload, timeout=self.answer_timeout)
            if status >= 400:
                return 502, {'error': f'CitrineOS refused to send {what} (HTTP {status})', 'citrineos': body}
            confirmations = body if isinstance(body, list) else [body]
            sent = sum(1 for confirmation in confirmations
                       if isinstance(confirmation, dict) and confirmation.get('success'))
            if sent == 0:
                return 502, {'error': f'CitrineOS did not send {what}', 'citrineos': body}
            if sent < len(confirmations):
                log.warning('   CitrineOS sent only %d of the %d requests for %s: %s',
                            sent, len(confirmations), what, body)
            answers = self.waiters.wait(token, sent, deadline)
            if len(answers) < sent:
                # The request was sent, so the Manual Action was performed. The test sees what the station did.
                log.warning('   no answer from the station to %s within %.0f s (%d of %d)',
                            what, self.answer_timeout, len(answers), sent)
                return 200, {'sent': sent, 'answers': answers, 'warning': 'The station did not answer in time'}
            return 200, answers[0] if len(answers) == 1 else {'answers': answers}
        finally:
            self.waiters.close(token)

    def _route(self, version, action):
        segment = action[:1].lower() + action[1:]
        with self._routes_lock:
            missing = self._routes is None or (version, segment) not in self._routes
            if missing and time.monotonic() - self._routes_loaded > 30:
                self._routes = self.citrine.message_routes()
                self._routes_loaded = time.monotonic()
            return (self._routes or {}).get((version, segment))

    def _callback_url(self, token):
        return f'{self.callback_base}/_cb/{token}'

    # Control endpoints without a single OCPP request

    def update_basic_auth_password(self, station):
        """A01: setOnCharger false makes CitrineOS generate a password, send it to the station in a
        SetVariablesRequest, wait for the answer, and store the password if the station accepted it."""
        token = self.waiters.open()
        try:
            status, body = self.citrine.call(
                'POST', '/commands/setStationPassword',
                {'tenantId': self.tenant_id, 'callbackUrl': self._callback_url(token)},
                {'ocppConnectionName': station, 'setOnCharger': False}, timeout=self.answer_timeout)
            answers = self.waiters.wait(token, 1, time.monotonic() + 2)
            if answers:
                # The station answered: the Manual Action was performed, whatever the station answered.
                return 200, answers[0]
            if status < 400 and isinstance(body, dict) and body.get('success'):
                return 200, body
            return 502, {'error': f'CitrineOS did not send a new password to {station}', 'citrineos': body}
        finally:
            self.waiters.close(token)

    def set_pending_boot(self, station, body):
        """The status of the station's next BootNotificationResponse, from its boot configuration."""
        boot_status = 'Pending' if body.get('pending') else 'Accepted'
        status, result = self.citrine.call(
            'PUT', '/commands/bootConfig', {'tenantId': self.tenant_id, 'ocppConnectionName': station},
            {'status': boot_status})
        if status >= 400:
            return 502, {'error': f'CitrineOS refused the boot configuration (HTTP {status})', 'citrineos': result}
        return 200, {'status': boot_status}

    def delete_certificate(self, version, station, body):
        """M04 (TC_M_20, TC_M_21), as an operator of CitrineOS deletes a certificate: CitrineOS asks the station for
        its installed certificates of the type (GetInstalledCertificateIdsRequest), and then deletes the one the
        station reported, with the certificateHashData of its answer (DeleteCertificateRequest, M04.FR.07). Returns
        the station's answer to the DeleteCertificateRequest."""
        certificate_type = (body or {}).get('certificateType')
        if not certificate_type:
            return 400, {'error': 'Missing certificateType'}
        status, installed = self.send_message(version, station, 'GetInstalledCertificateIds',
                                              {'certificateType': [certificate_type]})
        if status != 200:
            return status, installed
        chains = (installed.get('certificateHashDataChain') if isinstance(installed, dict) else None) or []
        hash_data = next((chain.get('certificateHashData') for chain in chains
                          if chain.get('certificateType') == certificate_type), None)
        if hash_data is None:
            return 409, {'error': f'{station} reported no installed {certificate_type}', 'station': installed}
        return self.send_message(version, station, 'DeleteCertificate', {'certificateHashData': hash_data})

    def set_master_pass_group_id(self, version, station):
        """C16 (TC_C_47 - TC_C_49 of 2.0.1 and 2.1, errata 2026-09, 6.3.1): CitrineOS sets its master pass group on
        the station, a SetVariablesRequest for AuthCtrlr.MasterPassGroupId. The group is that of the master pass
        idToken in docs/csms_setup.yaml, as provision.py stores it in CitrineOS."""
        return self.send_message(version, station, 'SetVariables', {'setVariableData': [{
            'component': {'name': 'AuthCtrlr'},
            'variable': {'name': 'MasterPassGroupId'},
            'attributeValue': self.master_pass_group,
        }]})

    def set_basic_auth_password(self, body):
        """Stores a password for the station. setOnCharger true: it is already set on the station, so
        CitrineOS only stores it."""
        station, password = body.get('station_id'), body.get('password')
        status, result = self.citrine.call(
            'POST', '/commands/setStationPassword', {'tenantId': self.tenant_id},
            {'ocppConnectionName': station, 'password': password, 'setOnCharger': True})
        if status == 400 or (isinstance(result, dict) and result.get('payload') == 'Invalid password'):
            return 422, {'error': PASSWORD_RULE, 'citrineos': result}
        if status >= 400 or not (isinstance(result, dict) and result.get('success')):
            return 502, {'error': f'CitrineOS did not store the password of {station}', 'citrineos': result}
        return 200, result

    def create_token(self, body):
        """Creates the ID token with that status, or gives it that status. CitrineOS looks up an OCPP 1.6 idTag
        by its value alone, so every Authorization with that value gets the status."""
        token_id, token_status = body.get('token_id'), body.get('status')
        if not token_id or not token_status:
            return 400, {'error': 'token_id and status are required'}
        rows = self._authorizations({'idToken': {'_eq': token_id}})
        now = now_iso()
        if rows:
            self.hasura.query(
                'mutation ($where: Authorizations_bool_exp!, $set: Authorizations_set_input!) '
                '{ update_Authorizations(where: $where, _set: $set) { affected_rows } }',
                {'where': {'id': {'_in': [row['id'] for row in rows]}},
                 'set': {'status': token_status, 'updatedAt': now}})
        else:
            self.hasura.query(
                'mutation ($object: Authorizations_insert_input!) { insert_Authorizations_one(object: $object) { id } }',
                {'object': {'idToken': token_id, 'status': token_status, 'tenantId': self.tenant_id,
                            'createdAt': now, 'updatedAt': now}})
        return 200, {'idToken': token_id, 'status': token_status}

    def set_driver_tariff(self, body):
        """I08: gives the idToken's Authorization a tariff of its own (tariff None removes it). The tariff is
        stored as CitrineOS stores the tariff of an accepted SetDefaultTariffRequest."""
        id_token, tariff = body.get('idToken') or {}, body.get('tariff')
        where = {'idToken': {'_eq': id_token.get('idToken')}}
        if id_token.get('type'):
            where['idTokenType'] = {'_eq': id_token['type']}
        rows = self._authorizations(where)
        if not rows:
            return 422, {'error': f'CitrineOS has no Authorization for the idToken {id_token}'}
        tariff_row_id = None
        if tariff:
            stored_tariff = {'currency': tariff.get('currency'), 'pricePerKwh': 0}
            for field in ('tariffId', 'validFrom', 'description', 'energy', 'chargingTime', 'idleTime', 'fixedFee',
                          'reservationTime', 'reservationFixed', 'minCost', 'maxCost'):
                if tariff.get(field) is not None:
                    stored_tariff[field] = tariff[field]
            status, result = self.citrine.call('PUT', '/commands/tariff', {'tenantId': self.tenant_id}, stored_tariff)
            if status >= 400 or not isinstance(result, dict) or 'id' not in result:
                return 502, {'error': f'CitrineOS refused the tariff (HTTP {status})', 'citrineos': result}
            tariff_row_id = result['id']
        self.hasura.query(
            'mutation ($where: Authorizations_bool_exp!, $set: Authorizations_set_input!) '
            '{ update_Authorizations(where: $where, _set: $set) { affected_rows } }',
            {'where': {'id': {'_in': [row['id'] for row in rows]}},
             'set': {'tariffId': tariff_row_id, 'updatedAt': now_iso()}})
        return 200, {'idToken': id_token, 'tariffId': tariff_row_id}

    def qr_code_payment(self, body):
        """C25: an EV driver opened the URL of the station's QR code. CitrineOS takes the station, EVSE and
        one-time password from the URL, as its payment web page does, validates the password, and continues
        the payment flow. The trigger API answers 200 for an invalid URL too, so CitrineOS's verdict is in the
        body."""
        qr_url = body.get('qrUrl') or ''
        payment = self._parse_qr_url(qr_url)
        if payment is None:
            return 200, {'accepted': False, 'reason': f'Not a QR code URL of this CSMS: {qr_url}'}
        status, result = self.citrine.call('POST', '/evdriver/webpayment/initiate', None,
                                           dict(payment, tenantId=self.tenant_id))
        return 200, {'accepted': status < 400, 'citrineosStatus': status, 'citrineos': result}

    def _parse_qr_url(self, qr_url):
        """The fields of the CitrineOS web payment for a URL
        <QR_CODE_BASE_URL>/{chargingstationid}/{evse}/{totp}/{version}, with the limits the EV Driver chose
        in its query (C25.FR.05: maxenergy in Wh; also maxcost and maxtime)."""
        url = urllib.parse.urlsplit(qr_url)
        base = urllib.parse.urlsplit(self.settings.get('QR_CODE_BASE_URL', ''))
        base_path = base.path.rstrip('/') + '/'
        if (url.scheme, url.netloc) != (base.scheme, base.netloc) or not url.path.startswith(base_path):
            return None
        parts = [urllib.parse.unquote(part) for part in url.path[len(base_path):].split('/')]
        if len(parts) != 4 or not parts[0] or not parts[1].isdigit() or not parts[2]:
            return None
        payment = {'identifier': parts[0], 'evseId': int(parts[1]), 'totp': parts[2]}
        query = dict(urllib.parse.parse_qsl(url.query))
        for name, field, kind in (('maxenergy', 'maxEnergy', float), ('maxcost', 'maxCost', float),
                                  ('maxtime', 'maxTime', int)):
            if name in query:
                try:
                    payment[field] = kind(query[name])
                except ValueError:
                    return None
        return payment

    def _authorizations(self, where):
        where = dict(where, tenantId={'_eq': self.tenant_id})
        return self.hasura.query(
            'query ($where: Authorizations_bool_exp!) { Authorizations(where: $where) { id } }',
            {'where': where})['Authorizations']


def _websocket_server_id(url):
    """The id of CitrineOS's WebSocket server that a station reaches at url: the one on the URL's port, or None."""
    try:
        port = urllib.parse.urlparse(url or '').port
        with open(WEBSOCKET_SERVERS) as file:
            servers = json.load(file)
    except (OSError, ValueError):
        return None
    return next((str(server['id']) for server in servers if port is not None and server.get('port') == port), None)


def _camel_case(kebab):
    return ''.join(part.capitalize() for part in kebab.split('-'))


def _short(value, limit=300):
    text = json.dumps(value, separators=(',', ':'))
    return text if len(text) <= limit else text[:limit] + '…'


class Handler(BaseHTTPRequestHandler):
    server_version = 'tzi-octt-citrineos-bridge'

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        try:
            body = json.loads(raw) if raw.strip() else {}
        except ValueError:
            self._reply(400, {'error': 'The body is not JSON'})
            return
        bridge = self.server.bridge
        if path.startswith('/_cb/'):
            if not bridge.waiters.deliver(path[len('/_cb/'):], body):
                log.info('   late station answer ignored: %s', _short(body))
            self._reply(200, {})
            return
        started = time.monotonic()
        log.info('-> %s %s', path, _short(body))
        try:
            status, payload = bridge.dispatch(path, body)
        except CitrineError as error:
            status, payload = 502, {'error': str(error), 'citrineos': error.body}
        except Exception as error:  # report it to the test instead of dropping the connection
            log.exception('trigger failed')
            status, payload = 500, {'error': repr(error)}
        log.info('<- %d %s (%.2f s)', status, _short(payload), time.monotonic() - started)
        self._reply(status, payload)

    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path != '/health':
            self._reply(404, {'error': 'Not found'})
            return
        bridge = self.server.bridge
        try:
            routes = len(bridge.citrine.message_routes())
            self._reply(200, {'citrineos': bridge.citrine.base_url, 'messageEndpoints': routes})
        except CitrineError as error:
            self._reply(503, {'citrineos': bridge.citrine.base_url, 'error': str(error)})

    def _reply(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass  # the bridge logs each trigger itself


def main():
    parser = argparse.ArgumentParser(description='The tzi-OCTT trigger API on top of CitrineOS.')
    parser.add_argument('--host', default='127.0.0.1', help='address to listen on (default %(default)s)')
    parser.add_argument('--port', type=int, default=5101, help='port to listen on (default %(default)s)')
    parser.add_argument('--citrineos', default='http://localhost:8080', help='CitrineOS REST API (default %(default)s)')
    parser.add_argument('--hasura', default='http://localhost:8090/v1/graphql',
                        help='Hasura GraphQL endpoint of the CitrineOS stack (default %(default)s)')
    parser.add_argument('--hasura-admin-secret', default=os.environ.get('HASURA_ADMIN_SECRET'),
                        help='Hasura admin secret, if the stack sets one (default: $HASURA_ADMIN_SECRET)')
    parser.add_argument('--callback-base',
                        help='URL at which CitrineOS reaches this bridge (default http://host.docker.internal:PORT)')
    parser.add_argument('--tenant-id', type=int, default=1, help='CitrineOS tenant of the stations (default %(default)s)')
    parser.add_argument('--answer-timeout', type=float, default=25,
                        help='seconds to wait for the station to answer (default %(default)s); the tests wait 30')
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', datefmt='%H:%M:%S')
    citrine = CitrineOS(args.citrineos, args.tenant_id)
    bridge = Bridge(citrine, Hasura(args.hasura, args.hasura_admin_secret),
                    args.callback_base or f'http://host.docker.internal:{args.port}', args.answer_timeout,
                    test_settings())
    try:
        log.info('CitrineOS %s has %d endpoints that send OCPP messages', args.citrineos,
                 len(citrine.message_routes()))
    except CitrineError as error:
        log.warning('CitrineOS is not reachable yet (%s); the bridge will retry on the first trigger', error)

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    server.bridge = bridge
    log.info('tzi-OCTT trigger API on http://%s:%d, callbacks from CitrineOS to %s', args.host, args.port,
             bridge.callback_base)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
