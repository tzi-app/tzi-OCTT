"""
Test case name      Set Display Message - Success
Test case Id        TC_O_01_CSMS
Use case Id(s)      O01
Requirement(s)      O01_FR_04

Requirement Details:
    O01.FR.04: When a CSMS sends a message to a Charging Station that does not belong to a transaction, the
               field: transactionId in the message field SHALL be omitted.
System under test   CSMS

Description         This test case describes how the CSMS can be requested to sent an SetDisplayMessageRequest
                    to the charging station. Depending on the given parameters the message shall be displayed
                    a certain way and at a certain moment on the Charging Station. These messages are
                    displayed additionally on a Charging Station and are not part of the firmware.

Purpose             To verify if the CSMS is able to send the request according to the DisplayMessage
                    mechanism as described in the OCPP specification.

Prerequisite(s)     N/a

Configuration State N/a

Memory State        N/a

Reusable State      N/a

Test Scenario
Manual Action: Request the CSMS to send a SetDisplayMessageRequest.

1. The CSMS sends a SetDisplayMessageRequest with:
    - state <Configured display message state>
2. The Test System responds with a SetDisplayMessageResponse with:
    - status Accepted

Tool validations
* Step 1:
    Message SetDisplayMessageRequest
    - message.id <Generated Id>
    - message.priority <Configured Priority>
    - message.message.format <Configured Format>
    - message.state <Configured State>

Post scenario validations:
    - N/a
"""

import asyncio
import os

import pytest

from charge_point import TziChargePoint21
from display_messages import (
    display_message,
    FORMAT,
    request_display_message,
    STATE,
    validate_message,
)
from reusable_states.booted import booted
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP21_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection",
                         [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_o_01(connection):
    assert connection.open
    cp = TziChargePoint21(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())
    await booted(cp)

    # Manual Action: Request the CSMS to send a SetDisplayMessageRequest.
    # 1. The CSMS sends a SetDisplayMessageRequest with:
    #    - state <Configured display message state>
    # 2. The Test System responds with a SetDisplayMessageResponse with:
    #    - status Accepted
    request = await request_display_message(cp, display_message(state=STATE))
    # message.id <Generated Id>, message.priority <Configured Priority>, message.message.format
    # <Configured Format>, message.state <Configured State>
    validate_message(request, state=STATE, format=FORMAT)

    await cp.stop_when_quiet(start_task)
