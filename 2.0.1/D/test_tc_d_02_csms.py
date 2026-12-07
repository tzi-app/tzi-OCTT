"""
Test case name      Send Local Authorization List - Differential Update
Test case Id        TC_D_02_CSMS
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
Purpose             To verify if the CSMS is able to send a Differential Local Authorization List according to the
                    mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to send a Local Authorization list to the Charging Station with type Differential and
               some idTokens in the message
1. The CSMS sends a GetLocalListVersionRequest
2. The Test System responds with a GetLocalListVersionResponse with versionNumber 1
3. The CSMS sends a SendLocalListRequest
4. The Test System responds with a SendLocalListResponse with status Accepted
   Note(s): If the Local Authorization List is too big for one message, step 1 and 2 will be repeated

Tool validations
* Step 1:
    Message SendLocalListRequest
    - updateType Differential
    - versionNumber <Bigger than currently configured in Test System>
    - localAuthorizationList <Not empty>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity. The trigger API has a call for each request of the CSMS: the
                              Manual Action is a call for the GetLocalListVersionRequest (call/GetLocalListVersion),
                              then one for the SendLocalListRequest (call/SendLocalList), with a versionNumber higher
                              than any before, from utils.new_local_list_version (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    LOCAL_LIST_VERSION      - the versionNumber of the station's list, which it answers in step 2: the versionNumber
                              currently configured in the Test System (default 1)
    VALID_ID_TOKEN          - an idToken of the list, one that the CSMS knows (default AABBCC01)
    VALID_ID_TOKEN_TYPE     - its type (default ISO14443)
    VALID_ID_TOKEN_2        - the other idToken of the list, one that the CSMS knows (default 100000C39B)
    VALID_ID_TOKEN_TYPE_2   - its type (default Central)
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
# idTokens that the CSMS knows: a Local Authorization List holds idTokens "as managed by the CSMS" (C13)
VALID_ID_TOKEN = {"idToken": os.environ['VALID_ID_TOKEN'], "type": os.environ['VALID_ID_TOKEN_TYPE']}
VALID_ID_TOKEN_2 = {"idToken": os.environ['VALID_ID_TOKEN_2'], "type": os.environ['VALID_ID_TOKEN_TYPE_2']}


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_d_02(connection):
    """Send Local Authorization List - Differential Update."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._local_list_version = LOCAL_LIST_VERSION
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Request the CSMS to send a Local Authorization list to the Charging Station with type
    # Differential and some idTokens in the message
    # 1. The CSMS sends a GetLocalListVersionRequest
    # 2. The Test System responds with a GetLocalListVersionResponse with versionNumber 1
    await cp.wait_for_request(cp._received_get_local_list_version, send_call(
        BASIC_AUTH_CP, 'GetLocalListVersion', {}))

    # 3. The CSMS sends a SendLocalListRequest
    # 4. The Test System responds with a SendLocalListResponse with status Accepted
    await cp.wait_for_request(cp._received_send_local_list, send_call(BASIC_AUTH_CP, 'SendLocalList', {
        'versionNumber': new_local_list_version(),
        'updateType': 'Differential',
        'localAuthorizationList': [
            {'idToken': VALID_ID_TOKEN, 'idTokenInfo': {'status': 'Accepted'}},
            {'idToken': VALID_ID_TOKEN_2, 'idTokenInfo': {'status': 'Accepted'}},
        ],
    }))
    request = cp._send_local_list_data

    # Tool validations "Step 1" (the SendLocalListRequest of step 3): updateType Differential, versionNumber <Bigger
    # than currently configured in Test System>, localAuthorizationList <Not empty>
    assert request['update_type'] == UpdateEnumType.differential, \
        f"Expected updateType Differential, got {request['update_type']}"
    assert request['version_number'] > LOCAL_LIST_VERSION, \
        f"Expected a versionNumber bigger than that of the station's list ({LOCAL_LIST_VERSION}), got " \
        f"{request['version_number']}"
    authorization_list = request['local_authorization_list']
    assert authorization_list, "Expected a localAuthorizationList that is not empty"
    # D01.FR.06: All IdTokens in the Local Authorization List SHALL be unique.
    id_tokens = [(entry['id_token']['id_token'], entry['id_token']['type']) for entry in authorization_list]
    assert len(set(id_tokens)) == len(id_tokens), f"The idTokens of the list are not unique (D01.FR.06): {id_tokens}"

    await cp.stop_when_quiet(start_task)
