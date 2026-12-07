"""
Test case name      Retrieve Log Information - Security Log - Success
Test case Id        TC_N_35_CSMS
Use case Id(s)      N01
Requirement(s)
System under test   CSMS

Requirement Details:
    N/a

Description         This test case covers the functionality of getting log information from a Charging Station. The
                    CSMS can request a Charging Station to upload a file with log information to a given location
                    (URL). The format of this log file is not prescribed. The Charging Station successfully uploads a
                    log file and gives information about the status of the upload by sending status notifications to
                    the CSMS.
Purpose             To verify if the CSMS is able to request a charging station to successfully upload a log as
                    described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          Charging Station has log information available.
Reusable State:        N/a

Main (Test scenario)
1. The CSMS sends a GetLogRequest
2. The Test System responds with a GetLogResponse
   with status Accepted
3. The Test System sends a LogStatusNotificationRequest with
   - status Uploading
   - requestId Same Id as the GetLogRequest
4. The CSMS responds with a LogStatusNotificationResponse .
5. The Test System sends a LogStatusNotificationRequest with
   - status Uploaded
   - requestId Same Id as the GetLogRequest
6. The Test System responds with a
   LogStatusNotificationResponse .

Tool validations
* Step 1:
Message GetLogRequest
- logType SecurityLog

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
    Step 1 asks the CSMS (trigger API call/GetLog) for a GetLogRequest for the security log. The station has the log
    available (the Memory State): it answers Accepted with the name of the file it uploads (N01.FR.01). The CSMS
    responds in step 6 (the test case says "Test System responds").
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201 import call as ocpp_call
from ocpp.v201.enums import LogEnumType, LogStatusEnumType, UploadLogStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_n_35():
    """Retrieve Log Information - Security Log - Success."""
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
    # Memory State: the station has log information available; 2. it responds Accepted
    cp._get_log_response_status = LogStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a GetLogRequest
    await cp.wait_for_request(cp._received_get_log, send_call(cp_id, "GetLog", {
        "logType": "SecurityLog",
        "requestId": 1,
        "log": {"remoteLocation": "https://example.com/logs"},
    }))

    # Tool validation step 1: logType SecurityLog
    log_type = cp._get_log_data['log_type']
    assert log_type == LogEnumType.security_log, f"Expected logType SecurityLog, got {log_type}"
    request_id = cp._get_log_data['request_id']
    logging.info(f"TC_N_35 steps 1-2: GetLogRequest, requestId {request_id}, answered Accepted")

    # 3. The station sends LogStatusNotificationRequest Uploading with the requestId of the GetLogRequest;
    # 4. the CSMS responds
    await cp.call(ocpp_call.LogStatusNotification(status=UploadLogStatusEnumType.uploading, request_id=request_id))

    # 5. The station sends LogStatusNotificationRequest Uploaded with the requestId of the GetLogRequest;
    # 6. the CSMS responds
    await cp.call(ocpp_call.LogStatusNotification(status=UploadLogStatusEnumType.uploaded, request_id=request_id))

    logging.info("TC_N_35 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
