"""
Test case name      Clear Monitoring - Rejected
Test case Id        TC_N_44_CSMS
Use case Id(s)      N06
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         A monitoring setting can be cleared (removed) by sending a ClearVariableMonitoringRequest with the
                    id of the monitoring setting.
Purpose             To verify if the CSMS is able to correctly read the respond from a charging station on a request to
                    clear a monitor that cannot be cleared as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        N/a

Main (Test scenario)
1. The CSMS sends a ClearVariableMonitoringRequest
2. The Test System responds with a
   ClearVariableMonitoringResponse with
   clearMonitoringResult[0].status Rejected

Tool validations
N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    Step 1 asks the CSMS (trigger API call/ClearVariableMonitoring) to clear monitor 1. The station answers Rejected for
    every id: a monitor that cannot be cleared (N06.FR.03).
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
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_n_44():
    """Clear Monitoring - Rejected."""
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
    # 2. The station responds Rejected for every monitor: clearMonitoringResult[0].status Rejected
    cp._clear_variable_monitoring_response_status = ClearMonitoringStatusEnumType.rejected
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a ClearVariableMonitoringRequest
    await cp.wait_for_request(cp._received_clear_variable_monitoring,
                              send_call(cp_id, "ClearVariableMonitoring", {"id": [1]}))

    logging.info(f"TC_N_44 completed: ClearVariableMonitoringRequest for ids "
                 f"{cp._clear_variable_monitoring_data['id']} answered Rejected")
    await cp.stop_when_quiet(start_task)
    await ws.close()
