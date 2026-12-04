"""
TC_N_18 - Clear Monitoring - Too many elements
Use case: N06 | Requirements: N06.FR.04
N06.FR.04: The CSMS SHALL NOT put more id elements in a ClearVariableMonitoringRequest than reported by the Charging Station via: ItemsPerMessageClearVariableMonitoring and BytesPerMessageClearVariableMonitoring.
System under test: CSMS

Description:
    CSMS is requested to clear more monitors than allowed in one request.

Purpose:
    To test that CSMS does not exceed the ItemsPerMessageClearVariableMonitoring amount of
    monitors in one request.

Main:
    1. CSMS sends GetVariablesRequest with Component.name = MonitoringCtrlr,
       Variable.name = ItemsPerMessage, Variable.instance = ClearVariableMonitoring
    2. OCTT responds GetVariablesResponse
    3. CSMS sends ClearVariableMonitoringRequest with a list of ids
       (should NOT exceed ItemsPerMessage)
    4. OCTT responds ClearVariableMonitoringResponse for each

Tool validations:
    * Two or more ClearVariableMonitoringRequest, so ItemsPerMessageClearVariableMonitoring
      ids is never exceeded.
    * OCTT responds with ClearVariableMonitoringResponse for each request.

Configuration:
    CSMS_ADDRESS              - WebSocket URL of the CSMS
    BASIC_AUTH_CP             - Charge Point identifier
    BASIC_AUTH_CP_PASSWORD    - Charge Point password
    CONFIGURED_CONNECTOR_ID   - Connector id (default 1)
    CSMS_ACTION_TIMEOUT       - Seconds to wait for CSMS action (default 30)

Implementation notes:
    - Steps 1-2: the CSMS is instructed through the trigger API's get-variables, so it reads the limit as a
      variable of the station. The station reports ItemsPerMessage = 3.
    - Step 3: one instruction through the trigger API's clear-variable-monitoring, for one more monitor id
      than the limit (the official test case: "these monitor ids do not have to exist"). The CSMS decides
      how to split them. The call returns once the CSMS has sent every request and received the answers.
    - Step 4: the station answers each request with a ClearVariableMonitoringResponse, one result per id.
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import (
    RegistrationStatusEnumType,
    ConnectorStatusEnumType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import get_variables, clear_variable_monitoring

logging.basicConfig(level=logging.INFO)

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


@pytest.mark.asyncio
async def test_tc_n_18():
    """Clear Monitoring - Too many elements."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if CSMS_ADDRESS.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)

    # The station's MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring]
    items_per_message = 3
    cp._get_variables_values['MonitoringCtrlr.ItemsPerMessage'] = str(items_per_message)

    start_task = asyncio.create_task(cp.start())

    # Boot and establish session
    boot_response = await cp.send_boot_notification()
    assert boot_response.status == RegistrationStatusEnumType.accepted

    await cp.send_status_notification(CONNECTOR_ID, ConnectorStatusEnumType.available)

    # Step 1-2: Instruct the CSMS to send a GetVariablesRequest for
    # MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring]; the station answers with the limit
    await get_variables(cp_id, [{
        "component": {"name": "MonitoringCtrlr"},
        "variable": {"name": "ItemsPerMessage", "instance": "ClearVariableMonitoring"},
    }])
    await asyncio.wait_for(
        cp._received_get_variables.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )
    assert cp._get_variables_data is not None
    logging.info(f"TC_N_18 step 1-2: GetVariablesRequest received: {cp._get_variables_data}")

    # Step 3: Instruct the CSMS to clear one more monitor than ItemsPerMessage allows.
    # Step 4: the station answers every ClearVariableMonitoringRequest; the call returns after the last answer.
    monitor_ids = list(range(1, items_per_message + 2))
    await clear_variable_monitoring(cp_id, monitor_ids)

    # Tool validation: two or more ClearVariableMonitoringRequests, none with more than ItemsPerMessage ids
    requests = cp._clear_variable_monitoring_requests
    logging.info(f"TC_N_18 step 3-4: {len(requests)} ClearVariableMonitoringRequest(s) for {monitor_ids}: "
                 f"{requests} (limit={items_per_message})")
    assert len(requests) >= 2, \
        f"Expected two or more ClearVariableMonitoringRequests for {len(monitor_ids)} ids, got {len(requests)}"
    for ids in requests:
        assert len(ids) <= items_per_message, \
            f"ClearVariableMonitoringRequest has {len(ids)} ids, exceeds ItemsPerMessage={items_per_message}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
