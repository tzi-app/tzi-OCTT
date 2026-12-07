"""
State               EVConnectedPostSession
System under test   CSMS
Description         This state will simulate that the Charging Station is in a state where the energy transfer has
                    been stopped and the transaction is NOT authorized to resume energy transfer without
                    re-authorization.
Before
    Configuration State: N/a
    Memory State: N/a
    Reusable State(s): If State is NOT StopAuthorized then execute Reusable State StopAuthorized

Main

1. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged
   transactionInfo.chargingState is EVConnected
   eventType is Updated
2. The CSMS responds with a TransactionEventResponse

Tool validations N/a
Post condition State is EVConnectedPostSession
"""

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import now_iso


async def ev_connected_post_session(cp: TziChargePoint, transaction_id: str, evse_id: int = CONFIGURED_EVSE_ID,
                                    connector_id: int = CONFIGURED_CONNECTOR_ID):
    """transaction_id: the transaction of the StopAuthorized state, which the caller has run before."""
    # 1. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged,
    #    transactionInfo.chargingState is EVConnected, eventType is Updated
    # 2. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateType.ev_connected},
        evse={'id': evse_id, 'connector_id': connector_id},
    ))
    assert response is not None, "No TransactionEventResponse"
