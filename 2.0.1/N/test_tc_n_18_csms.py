"""
Test case name      Clear Monitoring - Too many elements
Test case Id        TC_N_18_CSMS
Use case Id(s)      N06
Requirement(s)      N06.FR.04
System under test   CSMS

Requirement Details:
    N06.FR.04: The CSMS SHALL NOT put more id elements in a ClearVariableMonitoringRequest than reported by the Charging Station via: ItemsPerMessageClearVariableMonitoring and BytesPerMessageClearVariableMonitoring.

Description         CSMS is requested to clear more monitors than allowed in one request.
Purpose             To test that CSMS does not exceed the ItemsPerMessageClearVariableMonitoring amount of monitors in
                    one request.
Prerequisite(s)     CS has implemented device model monitoring and MonitoringCtrlr.Enabled = true.

Before (Preparations)
Configuration State:   This test requests the value of ItemsPerMessageClearVariableMonitoring and then instructs the
                       CSMS to clear (at least) one more monitor than allowed by this value. This value is 'read-only',
                       so it cannot be manipulated in the test. As a consequence, if the Charging Station supports more
                       monitor ids in the list, than can be set by the CSMS, then this cannot be tested.
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Instruct CSMS to send GetVariablesRequest with:
   Component.name MonitoringCtrlr
   Variable.name ItemsPerMessage
   Variable.instance ClearVariableMonitoring.
2. The Test System responds with:
   GetVariablesResponse
3. Instruct CSMS to clear more monitors than allowed in ItemsPerMessage.
   ClearVariableMonitoringRequest with a list of ids
   Note: these monitor ids do not have to exist.
4. The Test System responds with:
   ClearVariableMonitoringResponse

Tool validations
* Step 1:
Message: Two or more ClearVariableMonitoringRequest, so that the maximum number of
ItemsPerMessageClearVariableMonitoring ids is never exceeded.
Test System will reply with a ClearVariableMonitoringResponse for each ClearVariableMonitoringRequest, but the content
of the responses is irrelevant for the test.

Post scenario validations:
N/A

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    Step 1 is the trigger API's get-variables: the CSMS reads the limit from the station, which reports
    ItemsPerMessage = 3. Step 3 is one call of the trigger API's clear-variable-monitoring, for 4 monitor ids, one more
    than the limit: the CSMS decides how to split them, and the call returns once it has sent every request and received
    the answers. Together the requests have each of the 4 ids once. The station has no monitors with these ids, so it
    answers NotFound for each (N06.FR.02).
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import ClearMonitoringStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import get_variables, clear_variable_monitoring

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# The station's MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring]
CLEAR_MONITORING_ITEMS_PER_MESSAGE = 3


@pytest.mark.asyncio
async def test_tc_n_18():
    """Clear Monitoring - Too many elements."""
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
    cp._get_variables_values['MonitoringCtrlr.ItemsPerMessage'] = str(CLEAR_MONITORING_ITEMS_PER_MESSAGE)
    # Step 4: the ids do not exist at the station, which answers NotFound for each (N06.FR.02); the content of the
    # answers is irrelevant for the test
    cp._clear_variable_monitoring_response_status = ClearMonitoringStatusEnumType.not_found
    start_task = asyncio.create_task(cp.start())

    # 1. Instruct CSMS to send GetVariablesRequest for MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring];
    # 2. the station responds with the limit
    await cp.wait_for_request(cp._received_get_variables, get_variables(cp_id, [{
        "component": {"name": "MonitoringCtrlr"},
        "variable": {"name": "ItemsPerMessage", "instance": "ClearVariableMonitoring"},
    }]))
    logging.info(f"TC_N_18 steps 1-2: GetVariablesRequest {cp._get_variables_data}")

    # 3. Instruct CSMS to clear more monitors than allowed in ItemsPerMessage; 4. the station answers every
    # ClearVariableMonitoringRequest. The call returns after the last answer.
    monitor_ids = list(range(1, CLEAR_MONITORING_ITEMS_PER_MESSAGE + 2))
    await clear_variable_monitoring(cp_id, monitor_ids)

    # Tool validation: two or more ClearVariableMonitoringRequests, none with more than ItemsPerMessage ids. Together
    # they clear the monitors of step 3: each of its ids, once.
    requests = cp._clear_variable_monitoring_requests
    logging.info(f"TC_N_18 steps 3-4: {len(requests)} ClearVariableMonitoringRequest(s) for {monitor_ids}: "
                 f"{requests} (limit {CLEAR_MONITORING_ITEMS_PER_MESSAGE})")
    assert len(requests) >= 2, \
        f"Expected two or more ClearVariableMonitoringRequests for {len(monitor_ids)} ids, got {len(requests)}"
    for ids in requests:
        assert len(ids) <= CLEAR_MONITORING_ITEMS_PER_MESSAGE, \
            f"A ClearVariableMonitoringRequest has {len(ids)} ids, more than ItemsPerMessageClearVariableMonitoring " \
            f"{CLEAR_MONITORING_ITEMS_PER_MESSAGE} (N06.FR.04)"
    cleared_ids = sorted(monitor_id for ids in requests for monitor_id in ids)
    assert cleared_ids == sorted(monitor_ids), \
        f"The ClearVariableMonitoringRequests together must have each of the ids {monitor_ids} once, got {cleared_ids}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
