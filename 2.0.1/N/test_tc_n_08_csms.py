"""
Test case name      Set Variable Monitoring - One SetMonitoringData element
Test case Id        TC_N_08_CSMS
Use case Id(s)      N04
Requirement(s)      N04.FR.01, N04.FR.02, N04.FR.17
System under test   CSMS

Requirement Details:
    N04.FR.01: The Charging Station SHALL respond with an SetVariableMonitoringResponse with an equal (X) number of SetMonitoringResult elements, one for every SetMonitoringData element in the SetVariableMonitoringRequest.
        Precondition: When the Charging Station receives a SetVariableMonitoringRequest with an X number of SetMonitoringData elements
    N04.FR.02: Every SetMonitoringResult element in the SetVariableMonitoringResponse SHALL contain the same component and variable combination as one of the SetVariableMonitoringRequest elements in the SetVariableMonitoringRequest.
        Precondition: N04.FR.01
    N04.FR.17: It is RECOMMENDED to use a value of 1.
        Precondition: When the CSMS sends a SetVariableMonitoringRequest with type Delta for a Variable that is NOT of a numeric type

Description         CSMS sends a request to activate monitoring on one variable.
Purpose             To test that CSMS supports setting monitoring on one variable.
Prerequisite(s)     CS has implemented device model monitoring and MonitoringCtrlr.Enabled = true.

Before (Preparations)
Configuration State:   This test case activates monitoring on the following variable:
                       - Component "EVSE", evse <Configured evseId>, variable "AvailabilityState", monitor type Delta
                       It assumes, that no monitor is active on this variable prior to the test.
                       Note 1: this is a required variable for which a monitor can be expected to exist or it can be
                       configured.
                       Note 2: Any other component/variable combination that supports monitoring could also be used
                       for this test case.
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Request CSMS to install monitors on:
   - EVSE #<Configured evseId>, AvailabilityState, Delta, severity 8
2. Test System responds with:
   Message: SetVariableMonitoringResponse with
   setMonitoringResult[0].status = Accepted

Tool validations
* Step 1:
1. CSMS sends SetVariableMonitoringRequest with:
- setMonitoringData[0].value = 1, ← recommended value for Delta monitor
- setMonitoringData[0].type = Delta,
- setMonitoringData[0].severity = 8,
- setMonitoringData[0].component.name = "EVSE"
- setMonitoringData[0].component.evse.id = <Configured evseId>
- setMonitoringData[0].variable.name = "AvailabilityState"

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
    CONFIGURED_EVSE_ID      - <Configured evseId>: the EVSE of the monitor, which step 1 checks (default 1)
    Step 1 asks the CSMS (trigger API call/SetVariableMonitoring) to install the monitor. The request is one
    SetMonitoringData element, as the test case's name says. The station accepts the monitor and gives it an id
    (N04.FR.11).
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import MonitorEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONFIGURED_EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


@pytest.mark.asyncio
async def test_tc_n_08():
    """Set Variable Monitoring - One SetMonitoringData element."""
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

    # 1. Request CSMS to install monitors on EVSE #<Configured evseId>, AvailabilityState, Delta, severity 8;
    # 2. the station responds with setMonitoringResult[0].status Accepted (and the id it gives the monitor)
    await cp.wait_for_request(cp._received_set_variable_monitoring, send_call(cp_id, "SetVariableMonitoring", {
        "setMonitoringData": [{
            "value": 1,
            "type": "Delta",
            "severity": 8,
            "component": {"name": "EVSE", "evse": {"id": CONFIGURED_EVSE_ID}},
            "variable": {"name": "AvailabilityState"},
        }],
    }))

    # Tool validations step 1: one SetMonitoringData element (the test case's name), with these values
    set_monitoring_data = cp._set_variable_monitoring_data
    assert len(set_monitoring_data) == 1, \
        f"Expected one setMonitoringData element, got {len(set_monitoring_data)}: {set_monitoring_data}"
    item = set_monitoring_data[0]
    assert item.get('value') == 1, f"Expected setMonitoringData[0].value 1, got {item.get('value')}"
    assert item.get('type') == MonitorEnumType.delta, \
        f"Expected setMonitoringData[0].type Delta, got {item.get('type')}"
    assert item.get('severity') == 8, f"Expected setMonitoringData[0].severity 8, got {item.get('severity')}"
    component = item.get('component', {})
    assert component.get('name') == 'EVSE', \
        f"Expected setMonitoringData[0].component.name EVSE, got {component.get('name')}"
    assert (component.get('evse') or {}).get('id') == CONFIGURED_EVSE_ID, \
        f"Expected setMonitoringData[0].component.evse.id {CONFIGURED_EVSE_ID}, got {component.get('evse')}"
    variable = item.get('variable', {})
    assert variable.get('name') == 'AvailabilityState', \
        f"Expected setMonitoringData[0].variable.name AvailabilityState, got {variable.get('name')}"

    logging.info("TC_N_08 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
