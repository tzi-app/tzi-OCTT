"""
Test case name      Remote unlock Connector - Without ongoing transaction - Accepted
Test case Id        TC_F_06_CSMS
Use case Id(s)      F05
Requirement(s)      n/a
System under test   CSMS

Description         This test case describes how the CSMS can be requested to sent an UnlockConnectorRequest to the
                    charging station. It sometimes happens that a connector of a Charging Station socket does not unlock
                    correctly. This happens most of the time when there is tension on the charging cable. This means the
                    driver cannot unplug his charging cable from the Charging Station. To help a driver, the CSO can
                    send a UnlockConnectorRequest to the Charging Station. The Charging Station will then try to unlock
                    the connector again.
Purpose             To verify if the CSMS is able to perform the remote unlock connector mechanism as described at the
                    OCPP specification.
Prerequisite(s)

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a UnlockConnectorRequest
2. The Test System responds with a UnlockConnectorResponse with status Unlocked

Tool validations
* Step 1:
Message UnlockConnectorRequest
- evseId <Configured evseId>
- connectorId <Configured connectorId>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the evseId of the UnlockConnectorRequest that the test asks for
                               (trigger API: call/UnlockConnector), which step 1 checks (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: its connectorId, which step 1 checks (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
async def test_tc_f_06():
    """Remote unlock Connector - Without ongoing transaction - Accepted."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a UnlockConnectorRequest
    # 2. The Test System responds with a UnlockConnectorResponse with status Unlocked (the default of TziChargePoint)
    await cp.wait_for_request(cp._received_unlock_connector, send_call(BASIC_AUTH_CP, "UnlockConnector", {
        "evseId": EVSE_ID,
        "connectorId": CONNECTOR_ID,
    }))

    # Tool validation step 1: evseId <Configured evseId>, connectorId <Configured connectorId>
    assert cp._unlock_connector_data is not None
    assert cp._unlock_connector_data['evse_id'] == EVSE_ID, \
        f"Expected evseId={EVSE_ID}, got {cp._unlock_connector_data['evse_id']}"
    assert cp._unlock_connector_data['connector_id'] == CONNECTOR_ID, \
        f"Expected connectorId={CONNECTOR_ID}, got {cp._unlock_connector_data['connector_id']}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
