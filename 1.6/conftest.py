import os
import ssl
import sys
from pathlib import Path
import pytest
import pytest_asyncio
from websockets import InvalidStatusCode
from dataclasses import dataclass
import time

_VERSION_ROOT = Path(__file__).resolve().parent
_PROJECT_ROOT = _VERSION_ROOT.parent
for _path in (str(_VERSION_ROOT), str(_PROJECT_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from utils import close_station_connection, close_station_connections, connect_station
from utils import station_url

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']


def pytest_addoption(parser):
    parser.addoption(
        '--log-messages',
        action='store_true',
        default=False,
        help='Log all incoming/outgoing OCPP messages during tests',
    )


def _build_ssl_context():
    """Build an SSL context for wss:// connections, skipping cert verification for local dev."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca_cert = os.environ.get('TLS_CA_CERT')
    if ca_cert:
        ctx.load_verify_locations(ca_cert)
    else:
        ctx.verify_mode = ssl.CERT_NONE
    ctx.check_hostname = False
    return ctx


@dataclass
class MockConnection:
    open: bool
    status_code: int


@pytest_asyncio.fixture(autouse=True)
async def close_connections_after_test():
    """Closes the connections a test opened with connect_station(), also when the test failed."""
    yield
    await close_station_connections()


@pytest_asyncio.fixture
async def connection(request):
    """The Charge Point's connection to the Central System. request.param is (station ID, headers), or (station
    ID, headers, attempts) with attempts=1 for a test that checks that the Central System refuses the connection."""
    cp_name, headers, *attempts = request.param
    try:
        uri = station_url(cp_name)
        ssl_ctx = _build_ssl_context() if uri.startswith('wss://') else None
        ws = await connect_station(uri=uri,
                                   attempts=attempts[0] if attempts else None,
                                   subprotocols=['ocpp1.6'],
                                   extra_headers=headers,
                                   ssl=ssl_ctx)
    except InvalidStatusCode as e:
        yield MockConnection(open=False, status_code=e.status_code)
        return

    time.sleep(0.5)
    yield ws

    await close_station_connection(ws)
