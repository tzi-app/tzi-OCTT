"""
Test case name      Authorization by GroupId - Success
Test case Id        TC_C_39_CSMS
Use case Id(s)      C09
Requirement(s)      C09.FR.02, C09.FR.03
System under test   CSMS

Requirement Details:
    C09.FR.02: IdTokens that are part of the same group for authorization purposes SHALL have a common group identifier in the optional groupIdToken element in IdTokenInfo
    C09.FR.03: An EV Driver with a different, valid IdToken, but with the same groupIdToken SHALL be authorized to stop the transaction.
        Precondition: When a transaction has been authorized/started with a certain IdToken.

Description         This test case covers how a Charging Station can authorize an action for an EV Driver based on
                    GroupId information. This could for example be used if 2 people regularly use the same EV: they can
                    use their own IdToken (e.g. RFID card), and can deauthorize transactions that were started with the
                    other idToken (with the same GroupId).
Purpose             To verify if the CSMS is able to correctly handle the Authorization of idTokens with the same
                    GroupId according to the mechanism as described in the OCPP specification.
Prerequisite(s)     - N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          Two valid idTokens with the same GroupId are configured
Reusable State(s):     state is EVConnectedPreSession

Main (Test scenario)
1. The Test System sends an AuthorizeRequest with idToken.idToken <Configured valid_idtoken2_idtoken>
   idToken.type <Configured valid_idtoken2_type>
2. The CSMS responds with an AuthorizeResponse
3. The Test System sends a TransactionEventRequest with
   - triggerReason Authorized
   - idToken.idToken <Configured valid_idtoken_idtoken>
   - idToken.type <Configured valid_idtoken_type>
   if transaction was already started
   - eventType Updated
   else
   - eventType Started
4. The CSMS responds with a TransactionEventResponse
5. Execute Reusable State EnergyTransferStarted
6. The Test System sends an AuthorizeRequest with idToken.idToken <Configured valid_idtoken2_idtoken>
   idToken.type <Configured valid_idtoken2_type>
7. The CSMS responds with an AuthorizeResponse
8. The Test System sends a TransactionEventRequest with
   - triggerReason StopAuthorized
   - idToken.idToken <Configured valid_idtoken2_idtoken>
   - idToken.type <Configured valid_idtoken2_type>
   - eventType Updated
9. The CSMS responds with a TransactionEventResponse
10. Execute Reusable State EVConnectedPostSession
11. Execute Reusable State EVDisconnected

Tool validations
* Step 2:
Message AuthorizeResponse
- idTokenInfo.status Accepted
- idTokenInfo.groupIdToken.idToken <Configured groupIdToken>
* Step 4:
Message TransactionEventResponse
- idTokenInfo.status Accepted
- idTokenInfo.groupIdToken.idToken <Configured groupIdToken>
* Step 7:
Message AuthorizeResponse
- idTokenInfo.status Accepted
- idTokenInfo.groupIdToken.idToken <Configured groupIdToken>
* Step 9:
Message TransactionEventResponse
- idTokenInfo.status Accepted
- idTokenInfo.groupIdToken.idToken <Configured groupIdToken>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the CSMS for security profile 1, the station's profile
                               (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that the station verifies the CSMS's server certificate with, at a
                               wss:// address (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>, of step 3 (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    VALID_ID_TOKEN_2         - <Configured valid_idtoken2_idtoken>, of steps 1, 6 and 8 (default 100000C39B)
    VALID_ID_TOKEN_TYPE_2    - <Configured valid_idtoken2_type> (default Central)
    GROUP_ID                 - <Configured groupIdToken>: the group of both idTokens at the CSMS (Memory State)
                               (default GROUP001)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
"""

import asyncio
import pytest
import os

from ocpp.v201.enums import (
    AuthorizationStatusEnumType as AuthorizationStatusType,
    TriggerReasonEnumType as TriggerReasonType,
    TransactionEventEnumType as TransactionEventType,
)
from ocpp.v201.call import TransactionEvent
from ocpp.v201.datatypes import IdTokenType
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.ev_connected_post_session import ev_connected_post_session
from reusable_states.ev_disconnected import ev_disconnected
from utils import get_basic_auth_headers, now_iso, validate_schema

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_c_39(connection):
    token_id_1 = os.environ['VALID_ID_TOKEN']
    token_type_1 = os.environ['VALID_ID_TOKEN_TYPE']
    token_id_2 = os.environ['VALID_ID_TOKEN_2']
    token_type_2 = os.environ['VALID_ID_TOKEN_TYPE_2']
    group_id = os.environ['GROUP_ID']
    evse_id = CONFIGURED_EVSE_ID
    connector_id = CONFIGURED_CONNECTOR_ID

    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)

    start_task = asyncio.create_task(cp.start())

    # Before: state is EVConnectedPreSession. Its CablePluggedIn event starts the transaction (TxStartPoint
    # "EVConnected,Authorized", E01.FR.02).
    transaction_id = await ev_connected_pre_session(cp, evse_id=evse_id, connector_id=connector_id)

    # 1. The Test System sends an AuthorizeRequest with idToken.idToken <Configured valid_idtoken2_idtoken>,
    #    idToken.type <Configured valid_idtoken2_type>
    # 2. The CSMS responds with an AuthorizeResponse
    authorization_response_1 = await cp.send_authorization_request(id_token=token_id_2, token_type=token_type_2)

    assert authorization_response_1 is not None
    assert validate_schema(data=authorization_response_1, schema_file_name='../schema/AuthorizeResponse.json')
    # Tool validation step 2: idTokenInfo.status Accepted, idTokenInfo.groupIdToken.idToken <Configured groupIdToken>
    assert authorization_response_1.id_token_info['status'] == AuthorizationStatusType.accepted
    assert authorization_response_1.id_token_info.get('group_id_token') is not None, \
        "AuthorizeResponse has no idTokenInfo.groupIdToken"
    assert authorization_response_1.id_token_info['group_id_token']['id_token'] == group_id

    # 3. The Test System sends a TransactionEventRequest with triggerReason Authorized, idToken.idToken <Configured
    #    valid_idtoken_idtoken>, idToken.type <Configured valid_idtoken_type>. The transaction was already started (by
    #    the Before state), so eventType Updated.
    # 4. The CSMS responds with a TransactionEventResponse
    event = TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.authorized,
        seq_no=cp.next_seq_no(),
        transaction_info={
            "transaction_id": transaction_id,
            "charging_state": "EVConnected",
        },
        id_token=IdTokenType(id_token=token_id_1, type=token_type_1),
        evse={
            "id": evse_id,
            "connector_id": connector_id
        }
    )
    transaction_event_response_1 = await cp.send_transaction_event_request(event)

    assert transaction_event_response_1 is not None
    assert validate_schema(data=transaction_event_response_1,
                           schema_file_name='../schema/TransactionEventResponse.json')
    # Tool validation step 4: idTokenInfo.status Accepted, idTokenInfo.groupIdToken.idToken <Configured groupIdToken>
    assert transaction_event_response_1.id_token_info is not None, "TransactionEventResponse has no idTokenInfo"
    assert transaction_event_response_1.id_token_info.status == AuthorizationStatusType.accepted
    assert transaction_event_response_1.id_token_info.get('group_id_token') is not None, \
        "TransactionEventResponse has no idTokenInfo.groupIdToken"
    assert transaction_event_response_1.id_token_info.group_id_token.id_token == group_id

    # 5. Execute Reusable State EnergyTransferStarted: the EV is connected already (EVConnectedPreSession), so only
    #    its part 2
    await energy_transfer_started(cp, evse_id=evse_id, connector_id=connector_id, transaction_id=transaction_id,
                                  ev_connected=True)

    # 6. The Test System sends an AuthorizeRequest with idToken.idToken <Configured valid_idtoken2_idtoken>,
    #    idToken.type <Configured valid_idtoken2_type>
    # 7. The CSMS responds with an AuthorizeResponse
    authorization_response_2 = await cp.send_authorization_request(id_token=token_id_2, token_type=token_type_2)

    assert authorization_response_2 is not None
    assert validate_schema(data=authorization_response_2, schema_file_name='../schema/AuthorizeResponse.json')
    # Tool validation step 7: idTokenInfo.status Accepted, idTokenInfo.groupIdToken.idToken <Configured groupIdToken>
    assert authorization_response_2.id_token_info['status'] == AuthorizationStatusType.accepted
    assert authorization_response_2.id_token_info.get('group_id_token') is not None, \
        "AuthorizeResponse has no idTokenInfo.groupIdToken"
    assert authorization_response_2.id_token_info['group_id_token']['id_token'] == group_id

    # 8. The Test System sends a TransactionEventRequest with triggerReason StopAuthorized, idToken.idToken
    #    <Configured valid_idtoken2_idtoken>, idToken.type <Configured valid_idtoken2_type>, eventType Updated
    # 9. The CSMS responds with a TransactionEventResponse
    event = TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.stop_authorized,
        seq_no=cp.next_seq_no(),
        transaction_info={
            "transaction_id": transaction_id,
            "charging_state": "Charging",
        },
        id_token=IdTokenType(id_token=token_id_2, type=token_type_2),
        evse={
            "id": evse_id,
            "connector_id": connector_id
        }
    )
    transaction_event_response_2 = await cp.send_transaction_event_request(event)

    assert transaction_event_response_2 is not None
    assert validate_schema(data=transaction_event_response_2,
                           schema_file_name='../schema/TransactionEventResponse.json')
    # Tool validation step 9: idTokenInfo.status Accepted, idTokenInfo.groupIdToken.idToken <Configured groupIdToken>
    assert transaction_event_response_2.id_token_info is not None, "TransactionEventResponse has no idTokenInfo"
    assert transaction_event_response_2.id_token_info.status == AuthorizationStatusType.accepted
    assert transaction_event_response_2.id_token_info.get('group_id_token') is not None, \
        "TransactionEventResponse has no idTokenInfo.groupIdToken"
    assert transaction_event_response_2.id_token_info.group_id_token.id_token == group_id

    # 10. Execute Reusable State EVConnectedPostSession
    await ev_connected_post_session(cp, evse_id=evse_id, connector_id=connector_id, transaction_id=transaction_id)

    # 11. Execute Reusable State EVDisconnected
    await ev_disconnected(cp, evse_id=evse_id, connector_id=connector_id, transaction_id=transaction_id)

    await cp.stop_when_quiet(start_task)
