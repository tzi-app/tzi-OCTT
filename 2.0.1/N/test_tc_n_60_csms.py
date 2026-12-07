"""
Test case name      Get Monitoring Report - with component criteria and list of components/variables
Test case Id        TC_N_60_CSMS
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
                    given list of components and optionally with variables and that it handles an empty result set.
Prerequisite(s)     CS has implemented device model monitoring and MonitoringCtrlr.Enabled = true.

Before (Preparations)
Configuration State:   N/a
Memory State:          CSMS requests ClearVariableMonitoring ItemsPerMessage from CS.
Reusable State(s):     N/a

Main (Test scenario)
Manually instruct CSMS to get a report of monitors for:
- all ThresholdMonitoring
- and the variable Power of both ChargingStation and EVSE #1.
1. CSMS sends GetMonitoringReportRequest
2. Test System responds with:
   GetMonitoringReportResponse with:
   Status EmptyResultSet
Manually instruct CSMS to get a report of monitors for:
- all DeltaMonitoring
- and the variable AvailabilityState of both ChargingStation and EVSE #1.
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
- monitoringCriteria is DeltaMonitoring
- componentVariable[0].component.name = "ChargingStation"
- componentVariable[0].variable.name = "AvailabilityState"
- componentVariable[1].component.name = "EVSE"
- componentVariable[1].component.evse.id = <configured evseId>
- componentVariable[1].variable.name = "AvailabilityState"
* Step 3:
Message: GetMonitoringReportRequest
- monitoringCriteria = ThresholdMonitoring
- componentVariable[0].component.name = "ChargingStation"
- componentVariable[0].variable.name = "AvailabilityState"
- componentVariable[1].component.name = "EVSE"
- componentVariable[1].component.evse.id = <configured evseId>
- componentVariable[1].variable.name = "AvailabilityState"

Post scenario validations:
Check that CSMS shows the Delta monitors for AvailabilityState for both ChargingStation and EVSE #1.

--- Not part of the official test case ---

Following the specification: the test case contradicts itself. Its tool validations swap the monitoringCriteria of
steps 1 and 3 and name AvailabilityState in both, while its Manual Actions and its post scenario validation ask for
ThresholdMonitoring and Power in step 1 and DeltaMonitoring and AvailabilityState in step 3, and for Delta monitors on
AvailabilityState to be shown. The test follows the Manual Actions and the post scenario validation, which also fit the
specification: threshold monitors are for numeric variables such as Power (N07.FR.16/17), and AvailabilityState, an
optionList, is monitored with Delta monitors (N04.FR.17, N07.FR.19). It checks the request of each step with the form of
the tool validations: monitoringCriteria is the one criterion, componentVariable[0] is ChargingStation and
componentVariable[1] is EVSE <configured evseId>, with the variable of the Manual Action.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID      - <configured evseId>: EVSE #1 of the Manual Actions, componentVariable[1] of the requests
                              of steps 1 and 3, which the test checks (default 1)
    The Memory State is reached with the trigger API (get-variables): the CSMS reads
    MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring] from the station, which answers 3. The Manual Actions ask
    the CSMS (trigger API call/GetMonitoringReport) for the request of steps 1 and 3. In step 5 the station reports its
    Delta monitors (value 1, N04.FR.17) on the AvailabilityState of ChargingStation and of the EVSE. The post scenario
    validation is a manual check.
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


def component_variables(variable_name):
    """The componentVariable list of a Manual Action: the variable of ChargingStation and of EVSE #1."""
    return [
        {"component": {"name": "ChargingStation"}, "variable": {"name": variable_name}},
        {"component": {"name": "EVSE", "evse": {"id": CONFIGURED_EVSE_ID}}, "variable": {"name": variable_name}},
    ]


def assert_report_request(data, step, criterion, variable_name):
    """The request of a step: monitoringCriteria is the criterion, componentVariable[0] the variable of
    ChargingStation and componentVariable[1] that of EVSE <configured evseId>."""
    assert data['monitoring_criteria'] == [criterion], \
        f"Step {step}: expected monitoringCriteria [{criterion.value}], got {data['monitoring_criteria']}"
    component_variable = data['component_variable']
    assert component_variable is not None and len(component_variable) == 2, \
        f"Step {step}: expected two componentVariable elements, got {component_variable}"
    first, second = component_variable
    assert first.get('component', {}).get('name') == 'ChargingStation', \
        f"Step {step}: expected componentVariable[0].component.name ChargingStation, got {first.get('component')}"
    assert first.get('variable', {}).get('name') == variable_name, \
        f"Step {step}: expected componentVariable[0].variable.name {variable_name}, got {first.get('variable')}"
    assert second.get('component', {}).get('name') == 'EVSE', \
        f"Step {step}: expected componentVariable[1].component.name EVSE, got {second.get('component')}"
    assert (second.get('component', {}).get('evse') or {}).get('id') == CONFIGURED_EVSE_ID, \
        f"Step {step}: expected componentVariable[1].component.evse.id {CONFIGURED_EVSE_ID}, " \
        f"got {second.get('component')}"
    assert second.get('variable', {}).get('name') == variable_name, \
        f"Step {step}: expected componentVariable[1].variable.name {variable_name}, got {second.get('variable')}"


@pytest.mark.asyncio
async def test_tc_n_60():
    """Get Monitoring Report - with component criteria and list of components/variables."""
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

    # Manual Action: get a report of monitors for all ThresholdMonitoring and the variable Power of both
    # ChargingStation and EVSE #1. 1. CSMS sends GetMonitoringReportRequest; 2. the station responds EmptyResultSet
    cp._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.empty_result_set
    await cp.wait_for_request(cp._received_get_monitoring_report, send_call(cp_id, "GetMonitoringReport", {
        "requestId": 1,
        "monitoringCriteria": ["ThresholdMonitoring"],
        "componentVariable": component_variables("Power"),
    }))
    assert_report_request(cp._get_monitoring_report_data, 1, MonitoringCriterionEnumType.threshold_monitoring,
                          'Power')
    logging.info("TC_N_60 steps 1-2: ThresholdMonitoring, Power -> EmptyResultSet")

    # Manual Action: get a report of monitors for all DeltaMonitoring and the variable AvailabilityState of both
    # ChargingStation and EVSE #1. 3. CSMS sends GetMonitoringReportRequest; 4. the station responds Accepted
    cp._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.accepted
    await cp.wait_for_request(cp._received_get_monitoring_report, send_call(cp_id, "GetMonitoringReport", {
        "requestId": 2,
        "monitoringCriteria": ["DeltaMonitoring"],
        "componentVariable": component_variables("AvailabilityState"),
    }))
    assert_report_request(cp._get_monitoring_report_data, 3, MonitoringCriterionEnumType.delta_monitoring,
                          'AvailabilityState')

    # 5. The station sends NotifyMonitoringReportRequest with its Delta monitors for AvailabilityState of
    # ChargingStation and of the EVSE (value 1, N04.FR.17), for the requestId of step 3;
    # 6. CSMS sends NotifyMonitoringReportResponse
    await cp.send_notify_monitoring_report(
        request_id=cp._get_monitoring_report_data['request_id'],
        seq_no=0,
        monitor=[
            {
                'component': {'name': 'ChargingStation'},
                'variable': {'name': 'AvailabilityState'},
                'variable_monitoring': [{
                    'id': 1,
                    'transaction': False,
                    'value': 1.0,
                    'type': 'Delta',
                    'severity': 5,
                }],
            },
            {
                'component': {'name': 'EVSE', 'evse': {'id': CONFIGURED_EVSE_ID}},
                'variable': {'name': 'AvailabilityState'},
                'variable_monitoring': [{
                    'id': 2,
                    'transaction': False,
                    'value': 1.0,
                    'type': 'Delta',
                    'severity': 5,
                }],
            },
        ],
    )

    logging.info("TC_N_60 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
