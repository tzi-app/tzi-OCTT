"""
Test case name      Get Custom Report - with componentCriteria and component/variables
Test case Id        TC_B_18_CSMS
Use case Id(s)      B08
Requirement(s)      B08.FR.01, B08.FR.03
System under test   CSMS

Requirement Details:
    B08.FR.01: The Charging Station SHALL send a GetReportResponse with Accepted
        Precondition: NOT B08.FR.15 AND NOT B08.FR.16 AND When the Charging Station receives a GetReportRequest for supported criteria
    B08.FR.03: The Charging Station SHALL send the requested information, excluding the value of WriteOnly variables, via one or more NotifyReportRequest messages to the CSMS.
        Precondition: B08.FR.01

Description         CSMS requests a report of components that match both the component criteria
                    and the given list of components and variables.
Purpose             To test that CSMS supports requesting a report for both the component criteria and a given list of
                    components and optionally with variables and that it handles an empty result set.
Prerequisite(s)

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Manually instruct CSMS to get the value of:
   - EVSE #1::AvailabiltyState
   - from all Problem components
2. Test System responds with: GetReportResponse with status EmptyResultSet
3. Manually instruct CSMS to get the value of:
   - EVSE #1::AvailabiltyState
   - from all Available components
4. Test System responds with: GetReportResponse with status Accepted
5. Test System responds with: NotifyReportRequest
6. CSMS sends NotifyReportResponse

Tool validations
* Step 1:
    Message: GetReportRequest
    - componentCriteria = Problem
    - componentVariable[0].component.name = "EVSE"
    - componentVariable[0].component.evse.id = 1
    - componentVariable[0].variable.name = "AvailabilityState"
* Step 3:
    Message: GetReportRequest
    - componentCriteria is Available
    - componentVariable[0].component.name = "EVSE"
    - componentVariable[0].component.evse.id = 1
    - componentVariable[0].variable.name = "AvailabilityState"

Post scenario validations:
N/A

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity. The Manual Actions ask the CSMS (trigger API call/GetReport) for
                              the report of steps 1 and 3, with requestIds 1 and 2 (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.enums import GenericDeviceModelStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import get_report
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# EVSE #1 of the test case
EVSE_ID = 1
COMPONENT_VARIABLE = [{"component": {"name": "EVSE", "evse": {"id": EVSE_ID}},
                       "variable": {"name": "AvailabilityState"}}]


def validate_get_report_request(request, criterion, step):
    """Tool validations of steps 1 and 3: componentCriteria is <criterion>, componentVariable[0] is the
    AvailabilityState of the component EVSE with evse.id 1."""
    assert request.get('component_criteria') == [criterion], \
        f"Step {step}: expected GetReportRequest.componentCriteria [{criterion}], got " \
        f"{request.get('component_criteria')}"
    component_variable = request.get('component_variable') or []
    assert component_variable, f"Step {step}: expected a GetReportRequest with componentVariable"
    component = component_variable[0].get('component', {})
    variable = component_variable[0].get('variable', {})
    assert component.get('name') == 'EVSE', \
        f"Step {step}: expected componentVariable[0].component.name EVSE, got {component.get('name')}"
    assert (component.get('evse') or {}).get('id') == EVSE_ID, \
        f"Step {step}: expected componentVariable[0].component.evse.id {EVSE_ID}, got {component.get('evse')}"
    assert variable.get('name') == 'AvailabilityState', \
        f"Step {step}: expected componentVariable[0].variable.name AvailabilityState, got {variable.get('name')}"


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_18(connection):
    """Get Custom Report - with componentCriteria and component/variables: an empty and a non-empty result."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action:
    # 1. Manually instruct CSMS to get the value of: - EVSE #1::AvailabiltyState - from all Problem components
    # 2. Test System responds with: GetReportResponse with status EmptyResultSet
    cp._get_report_response_status = GenericDeviceModelStatusEnumType.empty_result_set
    await cp.wait_for_request(cp._received_get_report,
                              get_report(BASIC_AUTH_CP, ["Problem"], COMPONENT_VARIABLE, request_id=1))
    # Tool validations step 1
    validate_get_report_request(cp._get_report_data, 'Problem', 1)

    # Manual Action:
    # 3. Manually instruct CSMS to get the value of: - EVSE #1::AvailabiltyState - from all Available components
    # 4. Test System responds with: GetReportResponse with status Accepted
    cp._get_report_response_status = GenericDeviceModelStatusEnumType.accepted
    await cp.wait_for_request(cp._received_get_report,
                              get_report(BASIC_AUTH_CP, ["Available"], COMPONENT_VARIABLE, request_id=2))
    # Tool validations step 3
    request = cp._get_report_data
    validate_get_report_request(request, 'Available', 3)

    # 5. Test System responds with: NotifyReportRequest: the AvailabilityState of EVSE #1, with the requestId of the
    #    GetReportRequest of step 3 (B08.FR.04) and seqNo 0
    # 6. CSMS sends NotifyReportResponse
    await cp.send_notify_report(request_id=request['request_id'], seq_no=0, tbc=False, report_data=[{
        'component': {'name': 'EVSE', 'evse': {'id': EVSE_ID}},
        'variable': {'name': 'AvailabilityState'},
        'variable_attribute': [{'type': 'Actual', 'value': 'Available', 'mutability': 'ReadOnly'}],
        # valuesList: "Mandatory when dataType = OptionList, MemberList or SequenceList"
        'variable_characteristics': {'data_type': 'OptionList',
                                     'values_list': 'Available,Occupied,Reserved,Unavailable,Faulted',
                                     'supports_monitoring': True},
    }])

    await cp.stop_when_quiet(start_task)
