"""
State               Authorized
System under test   CSMS
Description         This state will simulate that the EV Driver is locally authorizing to start a transaction on the
                    simulated Charging Station.
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main

1. The Test System sends an AuthorizeRequest With idToken.idToken <Configured valid_idtoken_idtoken>
   idToken.type <Configured valid_idtoken_type>
2. The CSMS responds with an AuthorizeResponse
3. The Test System sends a TransactionEventRequest With triggerReason is Authorized
   idToken.idToken <Configured valid_idtoken_idtoken> idToken.type <Configured valid_idtoken_type>

If State is EVConnectedPreSession
then
    eventType is Updated
else
    eventType is Started

4. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 2: Message: AuthorizeResponse - idTokenInfo.status must be Accepted
* Step 4: Message: TransactionEventResponse - idTokenInfo.status must be Accepted
Post condition State is Authorized
"""

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import generate_transaction_id, now_iso


async def authorized(cp: TziChargePoint, id_token_id: str, id_token_type: str, transaction_id: str = None,
                     evse_id: int = CONFIGURED_EVSE_ID, connector_id: int = CONFIGURED_CONNECTOR_ID) -> str:
    """Returns the id of the transaction.

    transaction_id: the transaction that EVConnectedPreSession started, when State is EVConnectedPreSession: the
    TransactionEventRequest is then an Updated one of that transaction. None when no transaction has started yet:
    the Authorized event then starts one (eventType Started, a new transactionId), as TxStartPoint
    "EVConnected,Authorized" has it (E01.FR.03). A Started event carries the charging state, Idle: no EV is connected
    yet (E01.FR.18; Part 2 E: "a TransactionEventRequest(eventType = Started) always has a chargingState").
    """
    # 1. The Test System sends an AuthorizeRequest With idToken.idToken <Configured valid_idtoken_idtoken>
    #    idToken.type <Configured valid_idtoken_type>
    # 2. The CSMS responds with an AuthorizeResponse
    authorize_response = await cp.send_authorization_request(id_token=id_token_id, token_type=id_token_type)
    assert authorize_response is not None, "No AuthorizeResponse"
    # Tool validation step 2: idTokenInfo.status must be Accepted
    assert authorize_response.id_token_info.status == 'Accepted', \
        f"Expected AuthorizeResponse.idTokenInfo.status Accepted, got {authorize_response.id_token_info.status}"

    # 3. The Test System sends a TransactionEventRequest With triggerReason is Authorized and the idToken.
    #    If State is EVConnectedPreSession then eventType is Updated, else eventType is Started.
    # 4. The CSMS responds with a TransactionEventResponse
    if transaction_id is None:
        # The charging state goes from none to Idle, so the Started event includes it (E01.FR.18)
        event_type, transaction_id = TransactionEventType.started, generate_transaction_id()
        transaction_info = {'transaction_id': transaction_id, 'charging_state': ChargingStateType.idle}
    else:
        # The charging state of EVConnectedPreSession, EVConnected, does not change
        event_type = TransactionEventType.updated
        transaction_info = {'transaction_id': transaction_id}
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=event_type,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.authorized,
        seq_no=cp.next_seq_no(),
        transaction_info=transaction_info,
        id_token={'id_token': id_token_id, 'type': id_token_type},
        evse={'id': evse_id, 'connector_id': connector_id},
    ))
    assert response is not None, "No TransactionEventResponse"
    # Tool validation step 4: idTokenInfo.status must be Accepted. The request carries an idToken, so the CSMS SHALL
    # send idTokenInfo with an authorization status (E01.FR.12, E02.FR.02, E03.FR.02).
    assert response.id_token_info is not None, \
        "TransactionEventResponse has no idTokenInfo, which is required when the request has an idToken (E01.FR.12)"
    assert response.id_token_info.status == 'Accepted', \
        f"Expected TransactionEventResponse.idTokenInfo.status Accepted, got {response.id_token_info.status}"
    return transaction_id
