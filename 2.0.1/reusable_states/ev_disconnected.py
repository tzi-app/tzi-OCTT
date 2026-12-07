"""
State               EVDisconnected
System under test   CSMS
Description         This state will simulate that the EV and EVSE of the simulated Charging Station are disconnected,
                    after the charging session is authorized to stop.
Before
    Configuration State: N/a
    Memory State: N/a
    Reusable State(s):
        If State is NOT EVConnectedPostSession then execute Reusable State EVConnectedPostSession

Main

1. The Test System notifies the CSMS about the status change of the connector.
    Message: StatusNotificationRequest
        - connectorStatus is Available
    Message: NotifyEventRequest
        - trigger is Delta
        - actualValue is Available
        - component.name is Connector
        - variable.name is AvailabilityState
2. The CSMS responds accordingly.
3. The Test System sends a TransactionEventRequest With triggerReason is EVCommunicationLost
   transactionInfo.chargingState is Idle
   transactionInfo.stoppedReason is EVDisconnected
   eventType is Ended
4. The CSMS responds with a TransactionEventResponse

Tool validations N/a
Post condition State is EVDisconnected
"""

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    ConnectorStatusEnumType as ConnectorStatusType,
    ReasonEnumType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import now_iso


async def ev_disconnected(cp: TziChargePoint, transaction_id: str, evse_id: int = CONFIGURED_EVSE_ID,
                          connector_id: int = CONFIGURED_CONNECTOR_ID):
    """Returns the TransactionEventResponse of step 4.

    transaction_id: the transaction of the EVConnectedPostSession state, which the caller has run before.
    """
    # 1. The Test System notifies the CSMS about the status change of the connector.
    #    Message: StatusNotificationRequest - connectorStatus is Available
    #    Message: NotifyEventRequest - trigger is Delta, actualValue is Available, component.name is Connector,
    #             variable.name is AvailabilityState
    # 2. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusType.available, evse_id=evse_id, connector_id=connector_id)

    # 3. The Test System sends a TransactionEventRequest With triggerReason is EVCommunicationLost,
    #    transactionInfo.chargingState is Idle, transactionInfo.stoppedReason is EVDisconnected, eventType is Ended
    # 4. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.idle,
            'stopped_reason': ReasonEnumType.ev_disconnected,
        },
        evse={'id': evse_id, 'connector_id': connector_id},
    ))
    assert response is not None, "No TransactionEventResponse"
    return response
