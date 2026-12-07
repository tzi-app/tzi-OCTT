import os
import sys
from pathlib import Path
import pytest
import pytest_asyncio
from websockets import InvalidStatusCode
from dataclasses import dataclass
import time

# Keep imports stable after test tree moves:
# allow resolving helper modules from both repo root and version folder.
_VERSION_ROOT = Path(__file__).resolve().parent
_PROJECT_ROOT = _VERSION_ROOT.parent
for _path in (str(_VERSION_ROOT), str(_PROJECT_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from utils import build_default_ssl_context, close_station_connection, close_station_connections, connect_station
from utils import station_url
from tzi_charge_point import forget_reboots

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']


def pytest_addoption(parser):
    parser.addoption(
        '--log-messages',
        action='store_true',
        default=False,
        help='Log all incoming/outgoing OCPP messages during tests',
    )


@dataclass
class MockConnection:
    open: bool
    status_code: int

@pytest_asyncio.fixture(autouse=True)
async def close_connections_after_test():
    """Closes the connections a test opened with connect_station(), also when the test failed, and forgets the
    resets that its stations accepted (tzi_charge_point.forget_reboots)."""
    yield
    await close_station_connections()
    forget_reboots()


@pytest_asyncio.fixture
async def boots_accepted_after_test():
    """For a test that has the CSMS answer the station's boots Pending (trigger API set-pending-boot, TC_B_02, B_30,
    B_31): has the CSMS answer them Accepted again at the end of the test, also when the test failed, as the tests
    after it expect. set-pending-boot sends no OCPP message."""
    yield
    from trigger import set_pending_boot
    await set_pending_boot(os.environ['CP201_SP1'], pending=False)


@pytest_asyncio.fixture
async def connection(request):
    """The station's connection to the CSMS. request.param is (station ID, headers), or (station ID, headers,
    attempts) with attempts=1 for a test that checks that the CSMS refuses the connection."""
    cp_name, headers, *attempts = request.param
    try:
        uri = station_url(cp_name)
        ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
        ws = await connect_station(uri=uri,
                                   attempts=attempts[0] if attempts else None,
                                   subprotocols=['ocpp2.0.1'],
                                   extra_headers=headers,
                                   ssl=ssl_ctx)
    except InvalidStatusCode as e:
        yield MockConnection(open=False, status_code=e.status_code)
        return

    # Some delay is required by some CSMS prior to being able to handle data sent
    time.sleep(0.5)
    yield ws

    await close_station_connection(ws)
