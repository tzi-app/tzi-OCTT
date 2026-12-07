"""
State               EVConnectedPreSession
System under test   CSMS
Description         This state will simulate that the EV and EVSE of the simulated Charging Station are connected.
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main

1. The Test System notifies the CSMS about the status change of the connector
    Message: StatusNotificationRequest
        - connectorStatus is Occupied
    Message: NotifyEventRequest
        - trigger is Delta
        - actualValue is Occupied
        - component.name is Connector
        - variable.name is AvailabilityState
2. The CSMS responds accordingly.
3. The Test System sends a TransactionEventRequest With triggerReason is CablePluggedIn
   transactionInfo.chargingState is EVConnected evse.id <Configured evseId> evse.connectorId <Configured connectorId>

If State is Authorized
then
    eventType is Updated
else
    eventType is Started

4. The CSMS responds with a TransactionEventResponse

Tool validations N/a
Post condition State is EVConnectedPreSession
"""

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    ConnectorStatusEnumType as ConnectorStatusType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import generate_transaction_id, now_iso


async def ev_connected_pre_session(cp: TziChargePoint, evse_id: int = CONFIGURED_EVSE_ID,
                                   connector_id: int = CONFIGURED_CONNECTOR_ID, transaction_id: str = None) -> str:
    """Returns the id of the transaction.

    transaction_id: the transaction that Authorized started, when State is Authorized: the TransactionEventRequest is
    then an Updated one of that transaction. None when no transaction has started yet: the CablePluggedIn event then
    starts one (eventType Started, a new transactionId), as TxStartPoint "EVConnected,Authorized" has it (E01.FR.02).
    """
    # 1. The Test System notifies the CSMS about the status change of the connector
    #    Message: StatusNotificationRequest - connectorStatus is Occupied
    #    Message: NotifyEventRequest - trigger is Delta, actualValue is Occupied, component.name is Connector,
    #             variable.name is AvailabilityState
    # 2. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusType.occupied, evse_id=evse_id, connector_id=connector_id)

    # 3. The Test System sends a TransactionEventRequest With triggerReason is CablePluggedIn,
    #    transactionInfo.chargingState is EVConnected, evse.id <Configured evseId>, evse.connectorId <Configured
    #    connectorId>. If State is Authorized then eventType is Updated, else eventType is Started.
    # 4. The CSMS responds with a TransactionEventResponse
    if transaction_id is None:
        event_type, transaction_id = TransactionEventType.started, generate_transaction_id()
    else:
        event_type = TransactionEventType.updated
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=event_type,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.cable_plugged_in,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateType.ev_connected},
        evse={'id': evse_id, 'connector_id': connector_id},
    ))
    assert response is not None, "No TransactionEventResponse"
    return transaction_id
