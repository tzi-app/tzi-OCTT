"""A client for the EVtivity CSMS REST API, and the tzi-OCTT test settings.

Shared by bridge.py and provision.py. Standard library only.
"""

import json
import os
import pathlib
import threading
import urllib.error
import urllib.parse
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

# The operator account that EVtivity's compose file seeds (INITIAL_ADMIN_EMAIL, INITIAL_ADMIN_PASSWORD).
DEFAULT_EMAIL = 'admin@evtivity.local'
DEFAULT_PASSWORD = 'admin123'

# EVtivity waits up to 35 s for the station's answer to a command; a little longer here.
COMMAND_TIMEOUT = 40


class EvtivityError(Exception):
    """EVtivity could not be reached, or refused a request."""

    def __init__(self, message, status=None, body=None):
        super().__init__(message)
        self.status = status
        self.body = body


def http_json(method, url, body=None, headers=None, timeout=30):
    """Sends a request with a JSON body and returns (HTTP status, parsed body).

    HTTP errors are returned, not raised. Raises EvtivityError when the server cannot be reached."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header('Accept', 'application/json')
    if data is not None:
        request.add_header('Content-Type', 'application/json')
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, _parse(response.read())
    except urllib.error.HTTPError as error:
        return error.code, _parse(error.read())
    except (urllib.error.URLError, OSError) as error:
        raise EvtivityError(f'{method} {url}: {error}') from error


def _parse(raw):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors='replace')


class Evtivity:
    """EVtivity's REST API (/v1), signed in as an operator. The operator token expires: a request answered 401
    signs in again and is sent once more."""

    def __init__(self, base_url, email=DEFAULT_EMAIL, password=DEFAULT_PASSWORD, timeout=30):
        self.base_url = base_url.rstrip('/')
        self.email = email
        self.password = password
        self.timeout = timeout
        self._token = None
        self._lock = threading.Lock()
        self._station_db_ids = {}

    def sign_in(self):
        status, body = http_json('POST', f'{self.base_url}/v1/auth/login',
                                 {'email': self.email, 'password': self.password}, timeout=self.timeout)
        if status != 200 or not isinstance(body, dict) or not body.get('token'):
            raise EvtivityError(f'Sign-in as {self.email} answered HTTP {status}: {body}', status, body)
        with self._lock:
            self._token = body['token']

    def call(self, method, path, body=None, query=None, timeout=None):
        """Sends a request to /v1<path> and returns (HTTP status, parsed body)."""
        query = {name: value for name, value in (query or {}).items() if value is not None}
        url = f'{self.base_url}/v1{path}' + ('?' + urllib.parse.urlencode(query) if query else '')
        for attempt in range(2):
            if self._token is None:
                self.sign_in()
            status, answer = http_json(method, url, body, {'Authorization': f'Bearer {self._token}'},
                                       timeout or self.timeout)
            if status != 401 or attempt:
                return status, answer
            self._token = None
        return status, answer

    def checked(self, method, path, body=None, query=None, timeout=None, expect=(200, 201, 204)):
        """call(), raising EvtivityError unless the status is one of expect. Returns the parsed body."""
        status, answer = self.call(method, path, body, query, timeout)
        if status not in expect:
            raise EvtivityError(f'{method} /v1{path} answered HTTP {status}: {answer}', status, answer)
        return answer

    def command(self, ocpp_version, action, station_id, payload):
        """Sends the station an OCPP request through POST /v1/ocpp/commands/<v21|v16>/<action>, and returns
        (HTTP status, parsed body). EVtivity answers once the station has answered: 200 with the station's
        response in body['response']. OCPP 2.0.1 stations take the v21 routes."""
        version = 'v16' if ocpp_version == '1.6' else 'v21'
        return self.call('POST', f'/ocpp/commands/{version}/{action}', {'stationId': station_id, **payload},
                         timeout=COMMAND_TIMEOUT)

    def station(self, station_id):
        """The EVtivity station record of an OCPP station ID, or None."""
        answer = self.checked('GET', '/stations', query={'search': station_id, 'limit': 100})
        rows = answer.get('data', []) if isinstance(answer, dict) else answer
        for row in rows or []:
            if row.get('stationId') == station_id:
                self._station_db_ids[station_id] = row['id']
                return row
        return None

    def station_db_id(self, station_id):
        """EVtivity's own ID of a station, which its /stations/:id routes take."""
        if station_id not in self._station_db_ids:
            if self.station(station_id) is None:
                raise EvtivityError(f'EVtivity has no station {station_id}', 404)
        return self._station_db_ids[station_id]


def test_settings():
    """The settings of the tzi-OCTT tests: the defaults ("D:") of pytest.ini, overridden by environment
    variables of the same name, as pytest-env does for the tests."""
    settings = {}
    for line in (REPO_ROOT / 'pytest.ini').read_text().splitlines():
        line = line.strip()
        if line.startswith('D:') and '=' in line:
            name, value = line[2:].split('=', 1)
            settings[name.strip()] = value.strip()
    for name in settings:
        if name in os.environ:
            settings[name] = os.environ[name]
    return settings
