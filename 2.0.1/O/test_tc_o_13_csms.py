"""
Test case name      Set Display Message - Display message at StartTime
Test case Id        TC_O_13_CSMS
Use case Id(s)      O01
Requirement(s)      O01.FR.05
System under test   CSMS

Requirement Details:
    O01.FR.05: The CSMS MAY include a startTime and endTime when setting a message.

Description         This test case describes how the CSMS can be requested to sent an SetDisplayMessageRequest to the
                    charging station. Depending on the given parameters the message shall be displayed a certain way and
                    at a certain moment on the Charging Station. These messages are displayed additionally on a Charging
                    Station and are not part of the firmware.
Purpose             To verify if the CSMS is able to send the request with a startTime according to the DisplayMessage
                    mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to send a SetDisplayMessageRequest with a startTime.
1. The CSMS sends a SetDisplayMessageRequest
2. The Test System responds with a SetDisplayMessageResponse with status Accepted

Tool validations
* Step 1:
    Message SetDisplayMessageRequest
    - message.id <Generated Id>
    - message.startDateTime <Configured startDateTime>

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
    CONFIGURED_DISPLAY_MESSAGE_ID        - the id of the message that the Manual Action asks for (default 1)
    CONFIGURED_DISPLAY_MESSAGE_PRIORITY  - its priority (default NormalCycle)
    CONFIGURED_DISPLAY_MESSAGE_FORMAT    - its format (default UTF8)
    <Configured startDateTime> has no setting: it is 60 s after the Manual Action, a moment still to come when the CSMS
    sends the message (a fixed date would lie in the past).
"""
import asyncio
import os

import pytest

from display_messages import date_time_from_now, display_message, validate_message
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_13(connection):
    """Set Display Message - Display message at StartTime."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Request the CSMS to send a SetDisplayMessageRequest with a startTime.
    # 1. The CSMS sends a SetDisplayMessageRequest
    # 2. The Test System responds with a SetDisplayMessageResponse with status Accepted
    start_date_time = date_time_from_now(60)
    await cp.wait_for_request(cp._received_set_display_message, send_call(
        BASIC_AUTH_CP, 'SetDisplayMessage', {'message': display_message(startDateTime=start_date_time)}))

    # Tool validations step 1: message.id <Generated Id>, message.startDateTime <Configured startDateTime>
    validate_message(cp._set_display_message_data, priority=None, format=None, start_date_time=start_date_time)

    await cp.stop_when_quiet(start_task)
