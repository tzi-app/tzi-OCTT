"""
Test case name      Get a Specific Display Message - Id
Test case Id        TC_O_07_CSMS
Use case Id(s)      O04
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSO can request specific installed DisplayMessages configured via
                    OCPP in a Charging Station. The Charging Station can remove messages when they are out-dated, or
                    transactions have ended. It can be very useful for a CSO to be able to view to current list of
                    messages, so the CSO knows which messages are (still) configured.
Purpose             To verify if the CSMS is able to request a specific id message from the charging station according
                    to the mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          A display message is configured.
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a GetDisplayMessagesRequest
2. The Test System responds with a GetDisplayMessagesResponse with status Accepted
3. The Test System sends a NotifyDisplayMessagesRequest
4. The CSMS responds with a NotifyDisplayMessagesResponse.

Tool validations
* Step 1:
    Message GetDisplayMessagesRequest
    - id <Configured_Id>
    - priority <Omitted>
    - state <Omitted>
    - requestId <Generated Id>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                         - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                     - the address of the CSMS for security profile 1, the station's profile
                                           (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                          - the CA certificate that the station verifies the CSMS's server certificate
                                           with, at a wss:// address (default certs/ca.pem)
    CP201_SP1                            - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD               - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_DISPLAY_MESSAGE_ID        - <Configured_Id>: the id of the message of the Memory State, which step 1
                                           checks and the station reports in step 3 (default 1)
    CONFIGURED_DISPLAY_MESSAGE_PRIORITY  - its priority (default NormalCycle)
    CONFIGURED_DISPLAY_MESSAGE_FORMAT    - its format (default UTF8)
    The Memory State is the station's own: it holds the message from the start of the test, and the CSMS does not set
    it.
"""
import asyncio
import os

import pytest

from display_messages import MESSAGE_ID, display_message, validate_get_display_messages
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_07(connection):
    """Get a Specific Display Message - Id."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Memory State: A display message is configured: the one with <Configured_Id>. The station holds it from the
    # start, with <Configured Priority> and <Configured Format>.
    configured_message = display_message(MESSAGE_ID)

    # 1. The CSMS sends a GetDisplayMessagesRequest
    # 2. The Test System responds with a GetDisplayMessagesResponse with status Accepted
    await cp.wait_for_request(cp._received_get_display_messages, send_call(
        BASIC_AUTH_CP, 'GetDisplayMessages', {'requestId': 1, 'id': [MESSAGE_ID]}))
    request = cp._get_display_messages_data
    # Tool validations step 1: id <Configured_Id>, priority <Omitted>, state <Omitted>, requestId <Generated Id>
    validate_get_display_messages(request, message_id=MESSAGE_ID)

    # 3. The Test System sends a NotifyDisplayMessagesRequest: the configured message
    # 4. The CSMS responds with a NotifyDisplayMessagesResponse.
    response = await cp.send_notify_display_messages(request['request_id'], message_info=[configured_message])
    assert response is not None, "No NotifyDisplayMessagesResponse"

    await cp.stop_when_quiet(start_task)
