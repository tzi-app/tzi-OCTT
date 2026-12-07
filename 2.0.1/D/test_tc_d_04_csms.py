"""
Test case name      Send Local Authorization List - Full with empy list
Test case Id        TC_D_04_CSMS
Use case Id(s)      D01
Requirement(s)      D01.FR.01, D01.FR.06, D01.FR.18
System under test   CSMS

Requirement Details:
    D01.FR.01: SendLocalListRequest SHALL contain the type of update (updateType) and a version number (versionNumber) that the Charging Station MUST associate with the Local Authorization List after it has been updated.
    D01.FR.06: All IdTokens in the Local Authorization List SHALL be unique.
    D01.FR.18: versionNumber in a SendLocalListRequest SHALL be greater than 0.

Description         The CSMS sends a Local Authorization List which a Charging Station can use for the authorization of
                    idTokens. The list MAY be either a full list to replace the current list in the Charging Station or
                    it MAY be a differential list with updates to be applied to the current list in the Charging
                    Station.
Purpose             To verify if the CSMS is able to send a Full Local Authorization List without data according to the
                    mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to send a Local Authorization list to the Charging Station with type full and without
               AuthorizationData elements in the message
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

--- Not part of the official test case ---

Following the specification: localAuthorizationList <Empty> is a request without the field: the schema allows no empty
array (SendLocalListRequest.localAuthorizationList has minItems 1).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity. The test asks the CSMS for the list through the trigger API
                              (call/SendLocalList), with a versionNumber higher than any before, from
                              utils.new_local_list_version (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    LOCAL_LIST_VERSION      - the versionNumber of the station's list, which it answers to a GetLocalListVersionRequest
                              (default 1)
"""
import asyncio
import os

import pytest
from ocpp.v201.enums import UpdateEnumType

from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, new_local_list_version

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
LOCAL_LIST_VERSION = int(os.environ['LOCAL_LIST_VERSION'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_d_04(connection):
    """Send Local Authorization List - Full with empty list."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._local_list_version = LOCAL_LIST_VERSION
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Request the CSMS to send a Local Authorization list to the Charging Station with type full and
    # without AuthorizationData elements in the message (localAuthorizationList left out: minItems 1)
    # 1. The CSMS sends a SendLocalListRequest
    # 2. The Test System responds with a SendLocalListResponse with status Accepted
    await cp.wait_for_request(cp._received_send_local_list, send_call(BASIC_AUTH_CP, 'SendLocalList', {
        'versionNumber': new_local_list_version(),
        'updateType': 'Full',
    }))
    request = cp._send_local_list_data

    # Tool validations step 1: updateType Full, localAuthorizationList <Empty>
    assert request['update_type'] == UpdateEnumType.full, f"Expected updateType Full, got {request['update_type']}"
    assert not request['local_authorization_list'], \
        f"Expected no AuthorizationData elements, got {request['local_authorization_list']}"
    # D01.FR.18: versionNumber in a SendLocalListRequest SHALL be greater than 0.
    assert request['version_number'] > 0, f"Expected versionNumber > 0 (D01.FR.18), got {request['version_number']}"

    await cp.stop_when_quiet(start_task)
