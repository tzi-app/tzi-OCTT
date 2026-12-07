"""
Test case name      Set Monitoring Base - success
Test case Id        TC_N_05_CSMS
Use case Id(s)      N03
Requirement(s)      N03.FR.03, N03.FR.04, N03.FR.05
System under test   CSMS

Requirement Details:
    N03.FR.03: Then the Charging Station SHALL activate all preconfigured monitoring whilst leaving all installed custom monitors (including changed preconfigured monitors) intact.
        Precondition: N03.FR.01 AND When the Charging Station received a setMonitoringBaseRequest with monitoringBase All
    N03.FR.04: Then the Charging Station SHALL delete all custom monitors (including overruled pre-configured monitors) and activate the pre-configured monitors of the Charging Station.
        Precondition: N03.FR.01 AND When the Charging Station received a setMonitoringBaseRequest with monitoringBase FactoryDefault
    N03.FR.05: Then the Charging Station SHALL clear all custom and disable all pre-configured monitors. Only hard-wired monitors remain active.
        Precondition: N03.FR.01 AND When the Charging Station received a setMonitoringBaseRequest with monitoringBase HardWiredOnly

Description         CSMS sends a SetMonitoringBaseRequest for All, FactoryDefault and HardWiredOnly.
Purpose             To test that CSMS supports all three monitoring base types.
Prerequisite(s)     CS has implemented device model monitoring and MonitoringCtrlr.Enabled = true.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Instruct CSMS to set a monitoring base of All.
1. CSMS sends SetMonitoringBaseRequest
2. Test System responds with:
   SetMonitoringBaseResponse
Instruct CSMS to set a monitoring base of FactoryDefault.
3. Test System sends SetMonitoringBaseRequest
4. Test System responds with:
   SetMonitoringBaseResponse
Instruct CSMS to set a monitoring base of HardWiredOnly.
5. Test System sends SetMonitoringBaseRequest
6. The Test System responds with:
   SetMonitoringBaseResponse

Tool validations
* Step 1
Message: SetMonitoringBaseRequest
- monitoringBase = All
* Step 3
Message: SetMonitoringBaseRequest
- monitoringBase = FactoryDefault
* Step 6
Message: SetMonitoringBaseRequest
- monitoringBase = HardWiredOnly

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
    Each instruction asks the CSMS (trigger API call/SetMonitoringBase) for the request. The CSMS sends the requests of
    steps 3 and 5 (the test case says "Test System sends"), and the tool validation of "Step 6" is that of the request
    of step 5. The station answers each with Accepted.
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import MonitorBaseEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_n_05():
    """Set Monitoring Base - success."""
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

    # (step of the request, monitoringBase): steps 1, 3 and 5, each after its instruction; the station answers each
    # with SetMonitoringBaseResponse Accepted (steps 2, 4 and 6)
    for step, expected_base in [(1, MonitorBaseEnumType.all),
                                (3, MonitorBaseEnumType.factory_default),
                                (5, MonitorBaseEnumType.hard_wired_only)]:
        await cp.wait_for_request(cp._received_set_monitoring_base, send_call(cp_id, "SetMonitoringBase", {
            "monitoringBase": expected_base.value,
        }))

        # Tool validation: monitoringBase
        monitoring_base = cp._set_monitoring_base_data['monitoring_base']
        assert monitoring_base == expected_base, \
            f"Step {step}: expected monitoringBase {expected_base.value}, got {monitoring_base}"
        logging.info(f"TC_N_05 step {step}: SetMonitoringBaseRequest {expected_base.value}")

    logging.info("TC_N_05 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
