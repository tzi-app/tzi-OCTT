"""
Test case name      Send Local Authorization List - Full with empy list
Test case Id        TC_D_04_CSMS
Use case Id(s)      D01
Requirement(s)      D01_FR_01, D01_FR_06, D01_FR_18

Requirement Details:
    D01.FR.01: SendLocalListRequest SHALL contain the type of update (updateType) and a version number
               (versionNumber) that the Charging Station MUST associate with the Local Authorization List
               after it has been updated.
    D01.FR.06: All IdTokens in the Local Authorization List SHALL be unique.
        Note: No duplicate values are allowed.
    D01.FR.18: versionNumber in a SendLocalListRequest SHALL be greater than 0.
        Note: In GetLocalListVersionResponse the versionNumber = 0 has a special meaning: No Local List
              installed. So the value 0 should never be used.
System under test   CSMS

Description         The CSMS sends a Local Authorization List which a Charging Station can use for the
                    authorization of idTokens. The list MAY be either a full list to replace the current list
                    in the Charging Station or it MAY be a differential list with updates to be applied to the
                    current list in the Charging Station.

Purpose             To verify if the CSMS is able to send a Full Local Authorization List without data
                    according to the mechanism as described in the OCPP specification.

Prerequisite(s)     N/a

Configuration State N/a

Memory State        N/a

Reusable State      N/a

Test Scenario
Manual Action: Request the CSMS to send a Local Authorization list to the Charging Station with type full and
               without AuthorizationData elements in the message

1. The CSMS sends a SendLocalListRequest
2. The Test System responds with a SendLocalListResponse with status Accepted

Note(s): If the Local Authorization List is too big for one message, step 1 and 2 will be repeated

Tool validations
* Step 1:
    Message SendLocalListRequest
    - updateType Full
    - localAuthorizationList <Empty>

Post scenario validations:
    - N/a
"""

import asyncio
import os

import pytest

from charge_point import TziChargePoint21
from reusable_states.booted import booted
from trigger import send_call
from utils import get_basic_auth_headers, new_local_list_version

BASIC_AUTH_CP = os.environ['CP21_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
LOCAL_LIST_VERSION = int(os.environ['LOCAL_LIST_VERSION'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection",
                         [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_d_04(connection):
    assert connection.open
    cp = TziChargePoint21(BASIC_AUTH_CP, connection)
    cp.local_list_version = LOCAL_LIST_VERSION
    start_task = asyncio.create_task(cp.start())
    await booted(cp)

    # Manual Action: Request the CSMS to send a Local Authorization list to the Charging
    #                Station with type full and without AuthorizationData elements in the
    #                message
    # 1. The CSMS sends a SendLocalListRequest
    # 2. The Test System responds with a SendLocalListResponse with status Accepted
    #
    # A list without elements is sent by leaving localAuthorizationList out: the schema does
    # not allow an empty array.
    request = await cp.wait_for_request(
        'SendLocalList',
        manual_action=send_call(BASIC_AUTH_CP, 'SendLocalList', {
            'versionNumber': new_local_list_version(),  # higher than any before (D01.FR.19)
            'updateType': 'Full',
        }))

    assert request.update_type == 'Full', f"Expected updateType Full, got: {request.update_type}"
    assert not request.local_authorization_list, \
        f"Expected an empty localAuthorizationList, got: {request.local_authorization_list}"

    await cp.stop_when_quiet(start_task)
