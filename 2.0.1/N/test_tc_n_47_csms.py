"""
Test case name      Get Monitoring report - Report all
Test case Id        TC_N_47_CSMS
Use case Id(s)      N02
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         This test case describes how the CSMS requests the Charging Station to send a report about
                    configured monitoring settings per component and variable. Optionally, this list can be filtered on
                    monitoringCriteria and componentVariables.
Purpose             To verify if the CSMS is able to send a get monitor request omitting the monitoringCriteria and
                    componentVariable as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        N/a

Main (Test scenario)
1. The CSMS sends a GetMonitoringReportRequest
2. The Test System responds with a
   GetMonitoringReportResponse
3. The Test System sends a NotifyMonitoringReportRequest
4. The CSMS responds with a NotifyMonitoringReportResponse .
Note(s):
- If tbc is True at Step 3 then step 3 and 4 will be repeated

Tool validations
* Step 1:
Message GetMonitoringReportRequest
- monitoringCriteria omitted AND
- componentVariable omitted.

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
    Step 1 asks the CSMS (trigger API call/GetMonitoringReport) for a report of all monitors. The station answers
    Accepted and reports its one monitor, an UpperThreshold monitor on ChargingStation Power, in one
    NotifyMonitoringReportRequest (tbc false).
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
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_n_47():
    """Get Monitoring report - Report all."""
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
    # 2. The station responds with GetMonitoringReportResponse Accepted
    cp._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a GetMonitoringReportRequest
    await cp.wait_for_request(cp._received_get_monitoring_report,
                              send_call(cp_id, "GetMonitoringReport", {"requestId": 1}))

    # Tool validations step 1: monitoringCriteria omitted and componentVariable omitted
    criteria = cp._get_monitoring_report_data['monitoring_criteria']
    assert criteria is None, f"Expected monitoringCriteria to be omitted, got {criteria}"
    component_variable = cp._get_monitoring_report_data['component_variable']
    assert component_variable is None, f"Expected componentVariable to be omitted, got {component_variable}"
    logging.info("TC_N_47 steps 1-2: GetMonitoringReportRequest answered Accepted")

    # 3. The station sends NotifyMonitoringReportRequest with all its monitors, for the requestId of step 1 (one part:
    # tbc false); 4. the CSMS responds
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

    logging.info("TC_N_47 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
