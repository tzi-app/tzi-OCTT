"""
Test case name      Get Monitoring Report - with component criteria and component/variable
Test case Id        TC_N_03_CSMS
Use case Id(s)      N02
Requirement(s)      N02.FR.05, N02.FR.10
System under test   CSMS

Requirement Details:
    N02.FR.05: The set of monitors reported in one or more notifyMonitoringReportRequest messages is limited to the set defined by monitoringCriteria and componentVariables.
        Precondition: N02.FR.01 AND monitoringCriteria and componentVariables are NOT both absent.
    N02.FR.10: The Charging Station SHALL respond with a GetMonitoringReportResponse(status=EmptyResultSet).
        Precondition: When the Charging Station receives a GetMonitoringReportRequest with a combination of criteria which results in an empty result set.

Description         CSMS requests a report of monitors that match both the component criteria and the given list of
                    components and variables.
Purpose             To test that CSMS supports requesting a monitoring report for both the component criteria and a
                    given component and variable and that it handles an empty result set.
Prerequisite(s)     CS has implemented device model monitoring and MonitoringCtrlr.Enabled = true.

Before (Preparations)
Configuration State:   N/a
Memory State:          CSMS requests ClearVariableMonitoring ItemsPerMessage from CS.
Reusable State(s):     N/a

Main (Test scenario)
Manually instruct CSMS to get a report of monitors for:
- all DeltaMonitoring
- and the variable AvailabilityState for EVSE #1.
1. CSMS sends GetMonitoringReportRequest
2. Test System responds with:
   GetMonitoringReportResponse with:
   Status EmptyResultSet
Manually instruct CSMS to get a report of monitors for:
- all ThresholdMonitoring
- and the variable Power of ChargingStation.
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
- monitoringCriteria = DeltaMonitoring
- componentVariable[0].component.name = "EVSE"
- componentVariable[0].component.evse.id = <configured evseId>
- componentVariable[0].variable.name = "AvailabilityState"
* Step 3:
Message: GetMonitoringReportRequest
- monitoringCriteria = ThresholdMonitoring
- componentVariable[0].component.name = "ChargingStation"
- componentVariable[0].variable.name = "Power"

Post scenario validations:
Check that CSMS shows the Threshold monitors for Power for ChargingStation.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID      - <configured evseId>: the EVSE of the first Manual Action, which step 1 checks (default 1)
    The Memory State is reached with the trigger API (get-variables): the CSMS reads
    MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring] from the station, which answers 3. The Manual Actions ask
    the CSMS (trigger API call/GetMonitoringReport) for the request of steps 1 and 3; each names one variable, the
    componentVariable[0] of the request. The station reports one UpperThreshold monitor, on ChargingStation Power, in
    step 5. The post scenario validation is a manual check.
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import GenericDeviceModelStatusEnumType, MonitoringCriterionEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import get_variables, send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONFIGURED_EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])

# The station's MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring], which the CSMS reads in the Memory State
CLEAR_MONITORING_ITEMS_PER_MESSAGE = 3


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
    """componentVariable[0] of a request for one variable."""
    assert component_variable is not None and len(component_variable) == 1, \
        f"Expected one componentVariable element, got {component_variable}"
    return component_variable[0]


@pytest.mark.asyncio
async def test_tc_n_03():
    """Get Monitoring Report - with component criteria and component/variable."""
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

    # Manual Action: get a report of monitors for all DeltaMonitoring and the variable AvailabilityState of the EVSE.
    # 1. CSMS sends GetMonitoringReportRequest; 2. the station responds EmptyResultSet
    cp._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.empty_result_set
    await cp.wait_for_request(cp._received_get_monitoring_report, send_call(cp_id, "GetMonitoringReport", {
        "requestId": 1,
        "monitoringCriteria": ["DeltaMonitoring"],
        "componentVariable": [
            {"component": {"name": "EVSE", "evse": {"id": CONFIGURED_EVSE_ID}},
             "variable": {"name": "AvailabilityState"}},
        ],
    }))

    # Tool validations step 1
    criteria = cp._get_monitoring_report_data['monitoring_criteria']
    assert criteria == [MonitoringCriterionEnumType.delta_monitoring], \
        f"Expected monitoringCriteria [DeltaMonitoring], got {criteria}"
    element = the_component_variable(cp._get_monitoring_report_data['component_variable'])
    component, variable = element.get('component', {}), element.get('variable', {})
    assert component.get('name') == 'EVSE', \
        f"Expected componentVariable[0].component.name EVSE, got {component.get('name')}"
    assert (component.get('evse') or {}).get('id') == CONFIGURED_EVSE_ID, \
        f"Expected componentVariable[0].component.evse.id {CONFIGURED_EVSE_ID}, got {component.get('evse')}"
    assert variable.get('name') == 'AvailabilityState', \
        f"Expected componentVariable[0].variable.name AvailabilityState, got {variable.get('name')}"
    logging.info("TC_N_03 steps 1-2: DeltaMonitoring, EVSE AvailabilityState -> EmptyResultSet")

    # Manual Action: get a report of monitors for all ThresholdMonitoring and the variable Power of ChargingStation.
    # 3. CSMS sends GetMonitoringReportRequest; 4. the station responds Accepted
    cp._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.accepted
    await cp.wait_for_request(cp._received_get_monitoring_report, send_call(cp_id, "GetMonitoringReport", {
        "requestId": 2,
        "monitoringCriteria": ["ThresholdMonitoring"],
        "componentVariable": [{"component": {"name": "ChargingStation"}, "variable": {"name": "Power"}}],
    }))

    # Tool validations step 3
    criteria = cp._get_monitoring_report_data['monitoring_criteria']
    assert criteria == [MonitoringCriterionEnumType.threshold_monitoring], \
        f"Expected monitoringCriteria [ThresholdMonitoring], got {criteria}"
    element = the_component_variable(cp._get_monitoring_report_data['component_variable'])
    component, variable = element.get('component', {}), element.get('variable', {})
    assert component.get('name') == 'ChargingStation', \
        f"Expected componentVariable[0].component.name ChargingStation, got {component.get('name')}"
    assert variable.get('name') == 'Power', \
        f"Expected componentVariable[0].variable.name Power, got {variable.get('name')}"

    # 5. The station sends NotifyMonitoringReportRequest with its Threshold monitor for Power of ChargingStation, for
    # the requestId of step 3; 6. CSMS sends NotifyMonitoringReportResponse
    await cp.send_notify_monitoring_report(
        request_id=cp._get_monitoring_report_data['request_id'],
        seq_no=0,
        monitor=[{
            'component': {'name': 'ChargingStation'},
            'variable': {'name': 'Power'},
            'variable_monitoring': [{
                'id': 1,
                'transaction': False,
                'value': 100.0,
                'type': 'UpperThreshold',
                'severity': 5,
            }],
        }],
    )

    logging.info("TC_N_03 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
