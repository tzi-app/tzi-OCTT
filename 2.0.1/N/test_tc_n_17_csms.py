"""
Test case name      Set Monitoring Level - Out of range
Test case Id        TC_N_17_CSMS
Use case Id(s)      N05
Requirement(s)      N05.FR.02
System under test   CSMS

Requirement Details:
    N05.FR.02: The Charging Station SHALL send a setMonitoringLevelResponse with Rejected .
        Precondition: When the Charging Station receives a setMonitoringLevelRequest for a severity that is out of range

Description         CSMS sets a monitoring level.
Purpose             To test that CSMS supports the rejection of setting of a monitoring level.
Prerequisite(s)     The Test System will always reject the message, but normally this would only occur if the set
                    severity level is out of range.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Instruct CSMS to set a monitoring level with severity = 4
2. Test System responds with:
   SetMonitoringLevelResponse with
   Status is Rejected

Tool validations
* Step 1:
Message: SetMonitoringLevelRequest with:
severity = 4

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
    The instruction asks the CSMS (trigger API call/SetMonitoringLevel) for the request.
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import GenericStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_n_17():
    """Set Monitoring Level - Out of range."""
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
    # 2. The station responds with SetMonitoringLevelResponse status Rejected (the Prerequisite: it always does)
    cp._set_monitoring_level_response_status = GenericStatusEnumType.rejected
    start_task = asyncio.create_task(cp.start())

    # 1. Instruct CSMS to set a monitoring level with severity = 4
    await cp.wait_for_request(cp._received_set_monitoring_level,
                              send_call(cp_id, "SetMonitoringLevel", {"severity": 4}))

    # Tool validation step 1: severity = 4
    severity = cp._set_monitoring_level_data['severity']
    assert severity == 4, f"Expected severity 4, got {severity}"

    logging.info("TC_N_17 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
