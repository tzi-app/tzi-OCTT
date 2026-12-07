"""
Test case name      Get Base Report - SummaryInventory
Test case Id        TC_B_14_CSMS
Use case Id(s)      B07
Requirement(s)      B07.FR.09
System under test   CSMS

Requirement Details:
    B07.FR.09: Then the Charging Station SHALL respond with a NotifyReportRequest to report on components and variables related to the availability and condition of the Charging Station, notably operationalStatus of the Charging Station, EVSE and Connectors and any error condition.
        Precondition: B07.FR.01 AND When reportBase is SummaryInventory

Description         CSMS requests a SummaryInventory base report.
Purpose             To test that CSMS supports the SummaryInventory base report.
Prerequisite(s)     CSMS implementation supports the optional SummaryInventory report

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Manually instruct CSMS to retrieve a SummaryInventory report.
2. Test System responds with: GetBaseReportResponse

Tool validations
* Step 1:
    GetBaseReportRequest with:
    - requestId has integer value >= 0
    - reportBase = SummaryInventory

Post scenario validations:
CSMS receives all NotifyReportRequest message for this requestId and is able to show the result of summary inventory to
an operator.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the CSMS for security profile 1, the station's profile
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose AvailabilityState the report has: 1 to this number (default 1)
"""

import asyncio
import logging
import os

import pytest

from tzi_charge_point import CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from trigger import get_base_report
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

AVAILABILITY_STATES = 'Available,Occupied,Reserved,Unavailable,Faulted'


def availability_state(component, evse=None):
    """The ReportDataType of the AvailabilityState of a component (Available), with its VariableCharacteristics."""
    report = {
        'component': {'name': component},
        'variable': {'name': 'AvailabilityState'},
        'variable_attribute': [{'type': 'Actual', 'value': 'Available', 'mutability': 'ReadOnly'}],
        'variable_characteristics': {'data_type': 'OptionList', 'values_list': AVAILABILITY_STATES,
                                     'supports_monitoring': True},
    }
    if evse is not None:
        report['component']['evse'] = evse
    return report


def summary_inventory():
    """The availability and condition of the station (B07.FR.09 and its note): AvailabilityState of the Charging
    Station and of each EVSE. The connectors have the AvailabilityState of their EVSE, and no component is in an
    abnormal state, so nothing else is reported."""
    return [availability_state('ChargingStation')] + [
        availability_state('EVSE', {'id': evse_id}) for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1)]


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_14(connection):
    """Get Base Report - SummaryInventory: the CSMS requests a SummaryInventory report."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action:
    # 1. Manually instruct CSMS to retrieve a SummaryInventory report.
    # 2. Test System responds with: GetBaseReportResponse (status Accepted)
    await cp.wait_for_request(cp._received_get_base_report, get_base_report(BASIC_AUTH_CP, "SummaryInventory"))

    # Tool validations step 1: GetBaseReportRequest with requestId an integer value >= 0, reportBase SummaryInventory
    request_id = cp._get_base_report_data['request_id']
    report_base = cp._get_base_report_data['report_base']
    assert isinstance(request_id, int) and request_id >= 0, \
        f"Expected GetBaseReportRequest.requestId an integer >= 0, got {request_id!r}"
    assert report_base == 'SummaryInventory', \
        f"Expected GetBaseReportRequest.reportBase SummaryInventory, got {report_base}"

    # The report (B07.FR.03, B07.FR.04, B07.FR.09, B07.FR.10): one NotifyReportRequest with the requestId of the
    # request and seqNo 0. Post scenario validation (manual): the CSMS receives it and is able to show the summary
    # inventory to an operator.
    report_data = summary_inventory()
    await cp.send_notify_report(request_id=request_id, seq_no=0, report_data=report_data, tbc=False)
    logging.info(f"Post scenario validation (manual): the CSMS shows the summary inventory (AvailabilityState of the "
                 f"Charging Station and {CONFIGURED_NUMBER_OF_EVSES} EVSE(s)), requestId {request_id}")

    await cp.stop_when_quiet(start_task)
