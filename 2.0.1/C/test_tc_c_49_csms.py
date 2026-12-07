"""
Test case name      Stop Transaction with a Master Pass - Without UI
Test case Id        TC_C_49_CSMS
Use case Id(s)      C16
Requirement(s)      C16.FR.02
System under test   CSMS

Requirement Details:
    C16.FR.02: The Charging Station SHALL stop all ongoing transactions as described in use case E07.
        Precondition: User presents an IdToken that has a groupId equal to MasterPassGroupId AND the Charging Station does NOT have a UI.

Description         This test case covers how somebody with a Master Pass (User) can stop (selected) ongoing
                    transactions, so the cable becomes unlocked. This Master Pass can be configured in:
                    MasterPassGroupId. This could for example be usefull for Law Enforcement officials.
Purpose             To verify if the CSMS is able to correctly respond on a request to stop all transactions when an
                    idToken which has the MasterPass as GroupId is used and the Charging Station does not have a User
                    Interface according to the mechanism as described in the OCPP specification.
Prerequisite(s)     - N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          An idToken with the MastersPass as GroupId is configured
Reusable State(s):     State is EnergyTransferStarted for EVSE 1 with idToken valid idToken
                       State is EnergyTransferStarted for EVSE 2 with idToken valid idToken2

Main (Test scenario)
Manual action : trigger CSMS to set the masterPassGroupId
1. Test System sends SetVariablesRequest with: (a CSMS step: the errata place it in the CSMS column)
   - variable.name = "MasterPassGroupId"
   - component.name = "AuthCtrlr"
   - attributeValue = <Specified masterPassGroupId>
2. The Charging Station responds with SetVariablesResponse with attributeStatus = Accepted
3. The Test System sends an AuthorizeRequest with idToken.idToken <Configured masterpass_idtoken_idtoken>
   idToken.type <Configured masterpass_idtoken_type>
4. The CSMS responds with an AuthorizeResponse
5. The Test System sends a TransactionEventRequest with
   - transactionInfo.stoppedReason MasterPass
   - idToken.idToken <Configured valid_idtoken_idtoken>
   - idToken.type <Configured valid_idtoken_type>
   - eventType Ended
   for both EVSE
6. The CSMS responds with a TransactionEventResponse for both EVSE

Tool validations
* Step 4:
Message AuthorizeResponse
- idTokenInfo.status Accepted
- idTokenInfo.groupIdToken.idToken <masterPassGroupId from step 1>
* Step 6:
Message TransactionEventResponse
- idTokenInfo.status Accepted
- idTokenInfo.groupIdToken.idToken <masterPassGroupId from step 1>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Errata 2026-09: 6.3.1 (2026-04) removed <Configured MasterPassGroupId> from the OCTT: the CSMS provides the
MasterPassGroupId through a SetVariablesRequest. It added the Manual Action and steps 1-2 (the steps 1-4 of the test
case became steps 3-6), and the tool validations compare idTokenInfo.groupIdToken.idToken with the masterPassGroupId
from step 1 instead of <Configured masterPassGroupId>.
Following the specification: the TransactionEventRequests of step 5 carry the master pass idToken (<Configured
masterpass_idtoken_idtoken>), not <Configured valid_idtoken_idtoken>. The station stops the transactions as described
in use case E07 (C16.FR.02), whose TransactionEventRequest SHOULD include the idToken used to stop the authorization
(E07.FR.02): the master pass. The valid idTokens started the transactions, which idTokens of the master pass group SHALL
NOT do (C16.FR.03), so their idTokenInfo would not carry the masterPassGroupId that step 6 validates.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS              - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1          - the address of the CSMS for security profile 1, the station's profile
                                (default empty: CSMS_ADDRESS)
    TLS_CA_CERT               - the CA certificate that the station verifies the CSMS's server certificate with, at a
                                wss:// address (default certs/ca.pem)
    CP201_SP1                 - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD    - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN            - valid idToken: it starts the transaction on EVSE 1. Not in the master pass group
                                (C16.FR.03) (default AABBCC01)
    VALID_ID_TOKEN_TYPE       - its type (default ISO14443)
    VALID_ID_TOKEN_2          - valid idToken2: it starts the transaction on EVSE 2. Not in the master pass group
                                (C16.FR.03) (default 100000C39B)
    VALID_ID_TOKEN_TYPE_2     - its type (default Central)
    MASTERPASS_ID_TOKEN       - <Configured masterpass_idtoken_idtoken>, of step 3 and, following the specification, of
                                step 5: its group at the CSMS is the master pass group (default MASTERC47)
    MASTERPASS_ID_TOKEN_TYPE  - <Configured masterpass_idtoken_type> (default Central)
    CONFIGURED_CONNECTOR_ID   - <Configured connectorId>: the connector of EVSE 1 and of EVSE 2 (default 1)
    The Manual Action is the trigger API's set-master-pass-group-id: the CSMS sets its own master pass group, the group
    of its master pass idTokens, and the test takes the masterPassGroupId from the SetVariablesRequest. The station has
    two EVSEs here, EVSE 1 and EVSE 2, as the test case has.
"""

import asyncio
import pytest
import os

from ocpp.v201.enums import (
    AuthorizationStatusEnumType as AuthorizationStatusType,
    ChargingStateEnumType as ChargingStateType,
    TriggerReasonEnumType as TriggerReasonType,
    TransactionEventEnumType as TransactionEventType,
    ReasonEnumType,
)
from ocpp.v201.call import TransactionEvent
from ocpp.v201.datatypes import IdTokenType
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, TziChargePoint
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from trigger import set_master_pass_group_id
from utils import get_basic_auth_headers, now_iso, validate_schema

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


def master_pass_group_id(set_variable_data):
    """The attributeValue of AuthCtrlr.MasterPassGroupId in the CSMS's SetVariablesRequest, or None."""
    for item in set_variable_data or []:
        if (item.get('component', {}).get('name') == 'AuthCtrlr'
                and item.get('variable', {}).get('name') == 'MasterPassGroupId'):
            return item.get('attribute_value')
    return None


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_c_49(connection):
    token_id_1 = os.environ['VALID_ID_TOKEN']
    token_type_1 = os.environ['VALID_ID_TOKEN_TYPE']
    token_id_2 = os.environ['VALID_ID_TOKEN_2']
    token_type_2 = os.environ['VALID_ID_TOKEN_TYPE_2']
    masterpass_id = os.environ['MASTERPASS_ID_TOKEN']
    masterpass_type = os.environ['MASTERPASS_ID_TOKEN_TYPE']
    evse_id_1 = 1
    evse_id_2 = 2
    connector_id = CONFIGURED_CONNECTOR_ID

    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)

    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted for EVSE 1 with idToken valid idToken, and for EVSE 2 with idToken valid
    # idToken2. EnergyTransferStarted first executes Authorized ("If State is NOT Authorized"), whose Authorized event
    # starts the transaction with that idToken (TxStartPoint "EVConnected,Authorized", E01.FR.03).
    transaction_id_1 = await authorized(cp, token_id_1, token_type_1, evse_id=evse_id_1, connector_id=connector_id)
    await energy_transfer_started(cp, transaction_id_1, evse_id=evse_id_1, connector_id=connector_id)
    transaction_id_2 = await authorized(cp, token_id_2, token_type_2, evse_id=evse_id_2, connector_id=connector_id)
    await energy_transfer_started(cp, transaction_id_2, evse_id=evse_id_2, connector_id=connector_id)

    # Manual action: trigger CSMS to set the masterPassGroupId (the trigger API's set-master-pass-group-id: the CSMS
    # sets its own master pass group)
    # 1. The CSMS sends a SetVariablesRequest with variable.name "MasterPassGroupId", component.name "AuthCtrlr",
    #    attributeValue <Specified masterPassGroupId>
    # 2. The Charging Station responds with SetVariablesResponse with attributeStatus Accepted (the default)
    await cp.wait_for_request(cp._received_set_variables, set_master_pass_group_id(BASIC_AUTH_CP))
    group_id = master_pass_group_id(cp._set_variables_data)
    assert group_id is not None, \
        f"The SetVariablesRequest does not set AuthCtrlr.MasterPassGroupId: {cp._set_variables_data}"

    # 3. The Test System sends an AuthorizeRequest with idToken.idToken <Configured masterpass_idtoken_idtoken>,
    #    idToken.type <Configured masterpass_idtoken_type>
    # 4. The CSMS responds with an AuthorizeResponse
    auth_response = await cp.send_authorization_request(id_token=masterpass_id, token_type=masterpass_type)

    assert auth_response is not None
    assert validate_schema(data=auth_response, schema_file_name='../schema/AuthorizeResponse.json')
    # Tool validation step 4: idTokenInfo.status Accepted, idTokenInfo.groupIdToken.idToken <masterPassGroupId from
    # step 1>
    assert auth_response.id_token_info['status'] == AuthorizationStatusType.accepted
    assert auth_response.id_token_info.get('group_id_token') is not None, \
        "AuthorizeResponse has no idTokenInfo.groupIdToken"
    assert auth_response.id_token_info['group_id_token']['id_token'] == group_id

    # 5. The Test System sends a TransactionEventRequest with transactionInfo.stoppedReason MasterPass, eventType Ended,
    #    for both EVSE: without a UI the station stops all transactions (C16.FR.02).
    # 6. The CSMS responds with a TransactionEventResponse for both EVSE
    # Following the specification, the requests carry the master pass idToken, not <Configured valid_idtoken_idtoken>:
    # the station stops the transactions as described in use case E07 (C16.FR.02), with triggerReason StopAuthorized and
    # the idToken used to stop the authorization (E07.FR.02). The EV stays connected: chargingState EVConnected (C16,
    # figure 35).
    for transaction_id, evse_id in ((transaction_id_1, evse_id_1), (transaction_id_2, evse_id_2)):
        response = await cp.send_transaction_event_request(TransactionEvent(
            event_type=TransactionEventType.ended,
            timestamp=now_iso(),
            trigger_reason=TriggerReasonType.stop_authorized,
            seq_no=cp.next_seq_no(),
            transaction_info={
                "transaction_id": transaction_id,
                "charging_state": ChargingStateType.ev_connected,
                "stopped_reason": ReasonEnumType.master_pass,
            },
            id_token=IdTokenType(id_token=masterpass_id, type=masterpass_type),
            evse={
                "id": evse_id,
                "connector_id": connector_id
            }
        ))

        assert response is not None
        assert validate_schema(data=response, schema_file_name='../schema/TransactionEventResponse.json')
        # Tool validation step 6: idTokenInfo.status Accepted, idTokenInfo.groupIdToken.idToken <masterPassGroupId
        # from step 1>
        assert response.id_token_info is not None, f"TransactionEventResponse (EVSE {evse_id}) has no idTokenInfo"
        assert response.id_token_info.status == AuthorizationStatusType.accepted
        assert response.id_token_info.get('group_id_token') is not None, \
            f"TransactionEventResponse (EVSE {evse_id}) has no idTokenInfo.groupIdToken"
        assert response.id_token_info.group_id_token.id_token == group_id

    await cp.stop_when_quiet(start_task)
