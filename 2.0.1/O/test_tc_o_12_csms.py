"""
Test case name      Set Display Message - Replace DisplayMessage
Test case Id        TC_O_12_CSMS
Use case Id(s)      O06
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSO can replace a DisplayMessage that is previously configured in a
                    Charging Station. Replace the message content, but also all the given parameters with the new one.
Purpose             To verify if the CSMS is able to request to replace a display message according to the
                    DisplayMessage mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          A display message is configured.
Reusable State(s):     N/a

Main (Test scenario)
Manual Action:
- Request the CSMS to sent a display message with the same id as already configured one
1. The CSMS sends a SetDisplayMessageRequest with: message.id <Configured_Id> message.priority <Configured Priority>
2. The Test System responds with a SetDisplayMessageResponse with status Accepted

Tool validations
* Step 2:
    Message SetDisplayMessageRequest
    - message.id <Configured_Id>
    - message.priority <Configured Priority>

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
    CONFIGURED_DISPLAY_MESSAGE_ID        - <Configured_Id>: the id of the message of the Memory State, and of the one
                                           that replaces it, which step 1 checks (default 1)
    CONFIGURED_DISPLAY_MESSAGE_PRIORITY  - <Configured Priority>, of both messages, which step 1 checks
                                           (default NormalCycle)
    CONFIGURED_DISPLAY_MESSAGE_FORMAT    - the format of both messages (default UTF8)
    The Memory State is the station's own: it holds the message from the start of the test, and the CSMS does not set
    it.
"""
import asyncio
import os

import pytest

from display_messages import CONTENT, FORMAT, MESSAGE_ID, PRIORITY, display_message, validate_message
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_12(connection):
    """Set Display Message - Replace DisplayMessage."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Memory State: A display message is configured: the one with <Configured_Id>. The station holds it from the
    # start, with <Configured Priority> and <Configured Format>.
    configured_message = display_message(MESSAGE_ID)

    # Manual Action: Request the CSMS to sent a display message with the same id as already configured one: the
    # same id and priority, with new content.
    # 1. The CSMS sends a SetDisplayMessageRequest with: message.id <Configured_Id>
    #    message.priority <Configured Priority>
    # 2. The Test System responds with a SetDisplayMessageResponse with status Accepted
    replacement = dict(configured_message, message={'format': FORMAT, 'content': f'{CONTENT} (replaced)'})
    await cp.wait_for_request(cp._received_set_display_message, send_call(
        BASIC_AUTH_CP, 'SetDisplayMessage', {'message': replacement}))

    # Tool validations "Step 2" (the SetDisplayMessageRequest of step 1): message.id <Configured_Id>,
    # message.priority <Configured Priority>
    validate_message(cp._set_display_message_data, message_id=MESSAGE_ID, priority=PRIORITY, format=None)

    await cp.stop_when_quiet(start_task)
