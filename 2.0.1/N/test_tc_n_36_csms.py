"""
Test case name      Retrieve Log Information - Second Request
Test case Id        TC_N_36_CSMS
Use case Id(s)      N01
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         This test case covers the functionality of getting log information from a Charging Station. The
                    CSMS can request a Charging Station to upload a file with log information to a given location
                    (URL). The format of this log file is not prescribed. The Charging Station successfully uploads a
                    log file and gives information about the status of the upload by sending status notifications to
                    the CSMS.
Purpose             To verify if the CSMS is able to request a second request while the charging station is uploading
                    a log as described at the OCPP specification.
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
   - requestId Same Id as the GetLogRequest from Step 1
4. The CSMS responds with a LogStatusNotificationResponse.
5. The CSMS sends a GetLogRequest
6. The Test System responds with a GetLogResponse
   with status AcceptedCanceled
7. The Test System sends a LogStatusNotificationRequest with
   - status AcceptedCanceled
   - requestId Same Id as the GetLogRequest from Step 1
8. The CSMS responds with a LogStatusNotificationResponse.
9. The Test System sends a LogStatusNotificationRequest with
   - status Uploading
   - requestId Same Id as the GetLogRequest from Step 5
10. The CSMS responds with a LogStatusNotificationResponse .
11. The Test System sends a LogStatusNotificationRequest
    with
    - status Uploaded
    - requestId Same Id as the GetLogRequest from Step 5
12. The CSMS responds with a LogStatusNotificationResponse .

Tool validations
N/a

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
    Steps 1 and 5 ask the CSMS (trigger API call/GetLog) for a GetLogRequest for the diagnostics log, with requestId 1
    and 2. The station has the log available (the Memory State): it answers the first with Accepted, and the second,
    which cancels the upload in progress, with AcceptedCanceled (N01.FR.12); both name the file the station uploads.
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201 import call as ocpp_call
from ocpp.v201.enums import LogStatusEnumType, UploadLogStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_n_36():
    """Retrieve Log Information - Second Request."""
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
        "logType": "DiagnosticsLog",
        "requestId": 1,
        "log": {"remoteLocation": "https://example.com/logs"},
    }))
    first_request_id = cp._get_log_data['request_id']
    logging.info(f"TC_N_36 steps 1-2: first GetLogRequest, requestId {first_request_id}, answered Accepted")

    # 3. The station sends LogStatusNotificationRequest Uploading with the requestId of step 1; 4. the CSMS responds
    await cp.call(ocpp_call.LogStatusNotification(status=UploadLogStatusEnumType.uploading,
                                                  request_id=first_request_id))

    # 5. The CSMS sends a second GetLogRequest while the station uploads; 6. the station responds AcceptedCanceled
    cp._get_log_response_status = LogStatusEnumType.accepted_canceled
    await cp.wait_for_request(cp._received_get_log, send_call(cp_id, "GetLog", {
        "logType": "DiagnosticsLog",
        "requestId": 2,
        "log": {"remoteLocation": "https://example.com/logs"},
    }))
    second_request_id = cp._get_log_data['request_id']
    logging.info(f"TC_N_36 steps 5-6: second GetLogRequest, requestId {second_request_id}, answered AcceptedCanceled")

    # 7. The station sends LogStatusNotificationRequest AcceptedCanceled with the requestId of step 1;
    # 8. the CSMS responds
    await cp.call(ocpp_call.LogStatusNotification(status=UploadLogStatusEnumType.accepted_canceled,
                                                  request_id=first_request_id))

    # 9. The station sends LogStatusNotificationRequest Uploading with the requestId of step 5; 10. the CSMS responds
    await cp.call(ocpp_call.LogStatusNotification(status=UploadLogStatusEnumType.uploading,
                                                  request_id=second_request_id))

    # 11. The station sends LogStatusNotificationRequest Uploaded with the requestId of step 5; 12. the CSMS responds
    await cp.call(ocpp_call.LogStatusNotification(status=UploadLogStatusEnumType.uploaded,
                                                  request_id=second_request_id))

    logging.info("TC_N_36 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
