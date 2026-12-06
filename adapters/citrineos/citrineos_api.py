"""Clients for the CitrineOS REST API and its Hasura GraphQL API, and the tzi-OCTT test settings.

Shared by bridge.py and provision.py. Standard library only.
"""

import json
import os
import pathlib
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


class CitrineError(Exception):
    """CitrineOS or Hasura could not be reached, or refused a request."""

    def __init__(self, message, status=None, body=None):
        super().__init__(message)
        self.status = status
        self.body = body


def http_json(method, url, body=None, headers=None, timeout=30):
    """Sends a request with a JSON body and returns (HTTP status, parsed body).

    HTTP errors are returned, not raised. Raises CitrineError when the server cannot be reached."""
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
        raise CitrineError(f'{method} {url}: {error}') from error


def _parse(raw):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors='replace')


def now_iso():
    return datetime.now(timezone.utc).isoformat()


class CitrineOS:
    """The CitrineOS REST API: /ocpp/<version>/<module>/<action> sends an OCPP message, /commands/* the rest."""

    def __init__(self, base_url, tenant_id=1, timeout=30):
        self.base_url = base_url.rstrip('/')
        self.tenant_id = tenant_id
        self.timeout = timeout

    def call(self, method, path, query=None, body=None, timeout=None):
        query = {name: _query_value(value) for name, value in (query or {}).items() if value is not None}
        url = self.base_url + path + ('?' + urllib.parse.urlencode(query) if query else '')
        return http_json(method, url, body, timeout=timeout or self.timeout)

    def message_routes(self):
        """{(version, action): path} for every endpoint that sends an OCPP message, read from the OpenAPI
        document. action is the last path segment: the OCPP action with a lower-case first letter."""
        status, spec = self.call('GET', '/docs/json')
        if status != 200 or not isinstance(spec, dict):
            raise CitrineError(f'GET /docs/json answered HTTP {status}', status, spec)
        routes = {}
        for path, operations in spec.get('paths', {}).items():
            parts = path.strip('/').split('/')
            if len(parts) == 4 and parts[0] == 'ocpp' and 'post' in operations:
                routes[(parts[1], parts[3])] = path
        return routes


def _query_value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return value


class Hasura:
    """The Hasura GraphQL engine of the CitrineOS stack, which reads and writes the CitrineOS database."""

    def __init__(self, url, admin_secret=None, timeout=30):
        self.url = url
        self.headers = {'x-hasura-admin-secret': admin_secret} if admin_secret else {}
        self.timeout = timeout

    def query(self, document, variables=None):
        status, body = http_json('POST', self.url, {'query': document, 'variables': variables or {}},
                                 self.headers, self.timeout)
        if status != 200 or not isinstance(body, dict) or body.get('errors'):
            detail = body.get('errors') if isinstance(body, dict) else body
            raise CitrineError(f'Hasura answered HTTP {status}: {detail}', status, body)
        return body['data']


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
