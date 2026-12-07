"""
Test case name      Get a Specific Display Message - Unknown parameters
Test case Id        TC_O_11_CSMS
Use case Id(s)      O04
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSO can request specific installed DisplayMessages configured via
                    OCPP in a Charging Station. The Charging Station can remove messages when they are out-dated, or
                    transactions have ended. It can be very useful for a CSO to be able to view to current list of
                    messages, so the CSO knows which messages are (still) configured.
Purpose             To verify if the CSMS is able to request a specific id message from the charging station according
                    to the mechanism as described in the OCPP specification.
Prerequisite(s)     If the CSMS is able to send a GetDisplayMessage with an unknown id.

Before (Preparations)
Configuration State:   N/a
Memory State:          A display message is configured.
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a GetDisplayMessagesRequest
2. The Test System responds with a GetDisplayMessagesResponse with status Unknown

Tool validations
* Step 1:
    Message GetDisplayMessagesRequest
    - id <A different generated Id>
    - requestId <Generated Id>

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
    CONFIGURED_DISPLAY_MESSAGE_ID  - the id of the message of the Memory State. The test asks for the messages with
                                     another id, this one + 1000, and step 1 checks that the request does not have this
                                     one (default 1)
    The Memory State is the station's own: it holds the message from the start of the test, and the CSMS does not set
    it.
"""
import asyncio
import os

import pytest
from ocpp.v201.enums import GetDisplayMessagesStatusEnumType

from display_messages import MESSAGE_ID, display_message
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# A message id that the Test System does not have: not the id of the configured message
UNKNOWN_MESSAGE_ID = MESSAGE_ID + 1000


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_11(connection):
    """Get a Specific Display Message - Unknown parameters."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Memory State: A display message is configured. The station holds it from the start: a message with <Configured
    # Id>, <Configured Priority> and <Configured Format>.
    configured_id = display_message()['id']

    # Prerequisite: If the CSMS is able to send a GetDisplayMessage with an unknown id.
    # 1. The CSMS sends a GetDisplayMessagesRequest
    # 2. The Test System responds with a GetDisplayMessagesResponse with status Unknown
    cp._get_display_messages_response_status = GetDisplayMessagesStatusEnumType.unknown
    await cp.wait_for_request(cp._received_get_display_messages, send_call(
        BASIC_AUTH_CP, 'GetDisplayMessages', {'requestId': 1, 'id': [UNKNOWN_MESSAGE_ID]}))
    request = cp._get_display_messages_data

    # Tool validations step 1: id <A different generated Id>, requestId <Generated Id>
    assert request['id'], f"GetDisplayMessagesRequest.id must hold an id, got {request['id']}"
    assert configured_id not in request['id'], \
        f"GetDisplayMessagesRequest.id must be another id than that of the configured message ({configured_id}), " \
        f"got {request['id']}"
    assert request['request_id'] is not None, "GetDisplayMessagesRequest has no requestId"

    await cp.stop_when_quiet(start_task)
