"""
Test case name      Get all Display Messages - No DisplayMessages configured
Test case Id        TC_O_03_CSMS
Use case Id(s)      O03
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSO can request all the installed DisplayMessages configured via OCPP
                    in a Charging Station. The Charging Station can remove messages when they are out-dated, or
                    transactions have ended. It can be very useful for a CSO to be able to view to current list of
                    messages, so the CSO knows which messages are (still) configured.
Purpose             To verify if the CSMS can request to get all display messages according to the DisplayMessage
                    mechanism as described in the OCPP specification when no messages are configured.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a GetDisplayMessagesRequest
2. The Test System responds with a GetDisplayMessagesResponse with status Unknown

Tool validations
* Step 1:
    Message GetDisplayMessagesRequest
    - requestId <Generated request id>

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
"""
import asyncio
import os

import pytest
from ocpp.v201.enums import GetDisplayMessagesStatusEnumType

from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_03(connection):
    """Get all Display Messages - No DisplayMessages configured."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a GetDisplayMessagesRequest
    # 2. The Test System responds with a GetDisplayMessagesResponse with status Unknown
    cp._get_display_messages_response_status = GetDisplayMessagesStatusEnumType.unknown
    await cp.wait_for_request(cp._received_get_display_messages, send_call(
        BASIC_AUTH_CP, 'GetDisplayMessages', {'requestId': 1}))

    # Tool validations step 1: requestId <Generated request id>
    assert cp._get_display_messages_data['request_id'] is not None, "GetDisplayMessagesRequest has no requestId"

    await cp.stop_when_quiet(start_task)
