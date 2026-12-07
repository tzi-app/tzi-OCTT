"""
Test case name      Clear Display Message - Success
Test case Id        TC_O_04_CSMS
Use case Id(s)      O05
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSO can remove a specific message, configured via OCPP in a Charging
                    Station.
Purpose             To verify if the CSMS is able to request the Charging Station to clear a message according to the
                    mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          A display message is configured.
Reusable State(s):     N/a

Main (Test scenario)
Note: As a help method, a GetDisplayMessagesRequest is requested first for CSMS’s that implemented their
      ClearDisplayMessage as a combined feature.
1. The CSMS sends a ClearDisplayMessageRequest
2. The Test System responds with a ClearDisplayMessageResponse with status Accepted

Tool validations
* Step 1:
    Message ClearDisplayMessageRequest
    - id <Generated Id from set display message>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the station verifies the CSMS's server certificate with, at
                                     a wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_DISPLAY_MESSAGE_ID  - <Generated Id from set display message>: the id of the message of the Memory State,
                                     which step 1 checks (default 1)
    The Memory State is the station's own: it holds the message from the start of the test, and the CSMS does not set
    it.
"""
import asyncio
import os

import pytest

from display_messages import display_message
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_04(connection):
    """Clear Display Message - Success."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Memory State: A display message is configured. The station holds it from the start: a message with <Configured
    # Id>, <Configured Priority> and <Configured Format>.
    message_id = display_message()['id']

    # Note: As a help method, a GetDisplayMessagesRequest is requested first for CSMS’s that implemented their
    #       ClearDisplayMessage as a combined feature.
    # The Manual Action names the message to clear (the id of the configured message), so the help method is not
    # needed here.
    # 1. The CSMS sends a ClearDisplayMessageRequest
    # 2. The Test System responds with a ClearDisplayMessageResponse with status Accepted
    await cp.wait_for_request(cp._received_clear_display_message, send_call(
        BASIC_AUTH_CP, 'ClearDisplayMessage', {'id': message_id}))

    # Tool validations step 1: id <Generated Id from set display message>
    clear_id = cp._clear_display_message_data['id']
    assert clear_id == message_id, f"Expected ClearDisplayMessageRequest.id {message_id}, got {clear_id}"

    await cp.stop_when_quiet(start_task)
