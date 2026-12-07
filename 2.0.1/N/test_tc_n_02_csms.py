"""
Test case name      Get Monitoring Report - with component/variable
Test case Id        TC_N_02_CSMS
Use case Id(s)      N02
Requirement(s)      N02.FR.05, N02.FR.10
System under test   CSMS

Requirement Details:
    N02.FR.05: The set of monitors reported in one or more notifyMonitoringReportRequest messages is limited to the set defined by monitoringCriteria and componentVariables.
        Precondition: N02.FR.01 AND monitoringCriteria and componentVariables are NOT both absent.
    N02.FR.10: The Charging Station SHALL respond with a GetMonitoringReportResponse(status=EmptyResultSet).
        Precondition: When the Charging Station receives a GetMonitoringReportRequest with a combination of criteria which results in an empty result set.

Description         CSMS requests a report of monitors that match the the given list of components and variables.
Purpose             To test that CSMS supports requesting a monitoring report for a given component and variable and
                    that it handles an empty result set.
Prerequisite(s)     CS has implemented device model monitoring and MonitoringCtrlr.Enabled = true.

Before (Preparations)
Configuration State:   N/a
Memory State:          CSMS requests ClearVariableMonitoring ItemsPerMessage from CS.
Reusable State(s):     N/a

Main (Test scenario)
Manually instruct CSMS to get a report of monitors for:
- the variable Power of ChargingStation
1. CSMS sends GetMonitoringReportRequest
2. Test System responds with:
   GetMonitoringReportResponse with:
   Status EmptyResultSet
Manually instruct CSMS to get a report of monitors for:
- the variable AvailabilityState of EVSE #1.
3. CSMS sends GetMonitoringReportRequest
4. Test System responds with:
   GetMonitoringReportResponse with:
   Status Accepted
5. Test System responds with:
   NotifyMonitoringReportRequest
6. CSMS sends NotifyMonitoringReportResponse
Step 5 and 6 are repeated as often as needed to report all configuration variables.

Tool validations
* Step 1:
Message: GetMonitoringReportRequest
- componentVariable[0].component.name = "ChargingStation"
- componentVariable[0].component.instance is omitted.
- componentVariable[0].variable.name = "Power"
- componentVariable[0].variable.instance is omitted.
- monitoringCriteria is omitted.
* Step 3:
Message: GetMonitoringReportRequest
- componentVariable[1].component.name = "EVSE"
- componentVariable[1].component.instance is omitted.
- componentVariable[1].component.evse.id = 1
- componentVariable[1].variable.name = "AvailabilityState"
- componentVariable[1].variable.instance is omitted.
- monitoringCriteria is omitted.

Post scenario validations:
Check that CSMS shows the monitor for AvailabilityState for EVSE #1.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    The Memory State is reached with the trigger API (get-variables): the CSMS reads
    MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring] from the station, which answers 3. The Manual Actions ask
    the CSMS (trigger API call/GetMonitoringReport) for the request of steps 1 and 3. Each Manual Action names one
    variable, so the request of step 3 has one componentVariable: the test case's componentVariable[1] is read as that
    element, componentVariable[0]. The station reports one Delta monitor (value 1, N04.FR.17), on AvailabilityState of
    EVSE #1, in step 5. The post scenario validation is a manual check.
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import GenericDeviceModelStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import get_variables, send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# The station's MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring], which the CSMS reads in the Memory State
CLEAR_MONITORING_ITEMS_PER_MESSAGE = 3
# EVSE #1 of the test case
EVSE_ID = 1


async def memory_state_items_per_message(cp):
    """Memory State: CSMS requests ClearVariableMonitoring ItemsPerMessage from CS (a GetVariablesRequest for
    MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring], which the station answers)."""
    cp._get_variables_values['MonitoringCtrlr.ItemsPerMessage'] = str(CLEAR_MONITORING_ITEMS_PER_MESSAGE)
    await cp.wait_for_request(cp._received_get_variables, get_variables(cp.id, [{
        "component": {"name": "MonitoringCtrlr"},
        "variable": {"name": "ItemsPerMessage", "instance": "ClearVariableMonitoring"},
    }]))
    requested = [(item.get('component', {}).get('name'), item.get('variable', {}).get('name'),
                  item.get('variable', {}).get('instance')) for item in cp._get_variables_data]
    assert ('MonitoringCtrlr', 'ItemsPerMessage', 'ClearVariableMonitoring') in requested, \
        f"Expected the CSMS to request MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring], got {requested}"


def the_component_variable(component_variable):
    """The one componentVariable element of a request for one variable."""
    assert component_variable is not None and len(component_variable) == 1, \
        f"Expected one componentVariable element, got {component_variable}"
    return component_variable[0]


@pytest.mark.asyncio
async def test_tc_n_02():
    """Get Monitoring Report - with component/variable."""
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

    await memory_state_items_per_message(cp)

    # Manual Action: get a report of monitors for the variable Power of ChargingStation.
    # 1. CSMS sends GetMonitoringReportRequest; 2. the station responds EmptyResultSet
    cp._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.empty_result_set
    await cp.wait_for_request(cp._received_get_monitoring_report, send_call(cp_id, "GetMonitoringReport", {
        "requestId": 1,
        "componentVariable": [{"component": {"name": "ChargingStation"}, "variable": {"name": "Power"}}],
    }))

    # Tool validations step 1
    element = the_component_variable(cp._get_monitoring_report_data['component_variable'])
    component, variable = element.get('component', {}), element.get('variable', {})
    assert component.get('name') == 'ChargingStation', \
        f"Expected componentVariable[0].component.name ChargingStation, got {component.get('name')}"
    assert 'instance' not in component, \
        f"Expected componentVariable[0].component.instance to be omitted, got {component.get('instance')}"
    assert variable.get('name') == 'Power', \
        f"Expected componentVariable[0].variable.name Power, got {variable.get('name')}"
    assert 'instance' not in variable, \
        f"Expected componentVariable[0].variable.instance to be omitted, got {variable.get('instance')}"
    criteria = cp._get_monitoring_report_data['monitoring_criteria']
    assert criteria is None, f"Expected monitoringCriteria to be omitted, got {criteria}"
    logging.info("TC_N_02 steps 1-2: ChargingStation Power -> EmptyResultSet")

    # Manual Action: get a report of monitors for the variable AvailabilityState of EVSE #1.
    # 3. CSMS sends GetMonitoringReportRequest; 4. the station responds Accepted
    cp._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.accepted
    await cp.wait_for_request(cp._received_get_monitoring_report, send_call(cp_id, "GetMonitoringReport", {
        "requestId": 2,
        "componentVariable": [
            {"component": {"name": "EVSE", "evse": {"id": EVSE_ID}}, "variable": {"name": "AvailabilityState"}},
        ],
    }))

    # Tool validations step 3 (componentVariable[1] of the test case: the one element of the request)
    element = the_component_variable(cp._get_monitoring_report_data['component_variable'])
    component, variable = element.get('component', {}), element.get('variable', {})
    assert component.get('name') == 'EVSE', \
        f"Expected componentVariable.component.name EVSE, got {component.get('name')}"
    assert 'instance' not in component, \
        f"Expected componentVariable.component.instance to be omitted, got {component.get('instance')}"
    assert (component.get('evse') or {}).get('id') == EVSE_ID, \
        f"Expected componentVariable.component.evse.id {EVSE_ID}, got {component.get('evse')}"
    assert variable.get('name') == 'AvailabilityState', \
        f"Expected componentVariable.variable.name AvailabilityState, got {variable.get('name')}"
    assert 'instance' not in variable, \
        f"Expected componentVariable.variable.instance to be omitted, got {variable.get('instance')}"
    criteria = cp._get_monitoring_report_data['monitoring_criteria']
    assert criteria is None, f"Expected monitoringCriteria to be omitted, got {criteria}"

    # 5. The station sends NotifyMonitoringReportRequest with its monitor for AvailabilityState of EVSE #1, for the
    # requestId of step 3: a Delta monitor, value 1 as recommended for a variable that is not numeric (N04.FR.17);
    # 6. CSMS sends NotifyMonitoringReportResponse
    await cp.send_notify_monitoring_report(
        request_id=cp._get_monitoring_report_data['request_id'],
        seq_no=0,
        monitor=[{
            'component': {'name': 'EVSE', 'evse': {'id': EVSE_ID}},
            'variable': {'name': 'AvailabilityState'},
            'variable_monitoring': [{
                'id': 1,
                'transaction': False,
                'value': 1.0,
                'type': 'Delta',
                'severity': 5,
            }],
        }],
    )

    logging.info("TC_N_02 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
