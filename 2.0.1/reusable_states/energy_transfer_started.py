"""
State               EnergyTransferStarted
System under test   CSMS
Description         This state will simulate that there is transferring energy between the EV and EVSE of the simulated
                    Charging Station.
Before
    Configuration State: N/a
    Memory State: N/a
    Reusable State(s):
        If State is NOT Authorized then execute Reusable State Authorized
        If EVConnected is true
            then proceed to part 2
        Else
            proceed to part 1.

Main (Part 1)

1. The Test System notifies the CSMS about the status change of the connector.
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
   eventType is Updated
4. The CSMS responds with a TransactionEventResponse

Main (Part 2)

5. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged
   transactionInfo.chargingState is Charging eventType is Updated
6. The CSMS responds with a TransactionEventResponse

Tool validations N/a
Post condition
    State is EnergyTransferStarted
    EVConnected is true
"""

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    ConnectorStatusEnumType as ConnectorStatusType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import now_iso


async def energy_transfer_started(cp: TziChargePoint, transaction_id: str, evse_id: int = CONFIGURED_EVSE_ID,
                                  connector_id: int = CONFIGURED_CONNECTOR_ID, ev_connected: bool = False):
    """transaction_id: the transaction of the Authorized state, which the caller has run before (State is
    Authorized). ev_connected: EVConnected is true, the EV is connected already (EVConnectedPreSession): only part 2
    runs."""
    if not ev_connected:
        # Part 1
        # 1. The Test System notifies the CSMS about the status change of the connector.
        #    Message: StatusNotificationRequest - connectorStatus is Occupied
        #    Message: NotifyEventRequest - trigger is Delta, actualValue is Occupied, component.name is Connector,
        #             variable.name is AvailabilityState
        # 2. The CSMS responds accordingly.
        await cp.send_connector_status(ConnectorStatusType.occupied, evse_id=evse_id, connector_id=connector_id)

        # 3. The Test System sends a TransactionEventRequest With triggerReason is CablePluggedIn,
        #    transactionInfo.chargingState is EVConnected, evse.id <Configured evseId>, evse.connectorId <Configured
        #    connectorId>, eventType is Updated
        # 4. The CSMS responds with a TransactionEventResponse
        response = await cp.send_transaction_event_request(TransactionEvent(
            event_type=TransactionEventType.updated,
            timestamp=now_iso(),
            trigger_reason=TriggerReasonType.cable_plugged_in,
            seq_no=cp.next_seq_no(),
            transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateType.ev_connected},
            evse={'id': evse_id, 'connector_id': connector_id},
        ))
        assert response is not None, "No TransactionEventResponse"

    # Part 2
    # 5. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged,
    #    transactionInfo.chargingState is Charging, eventType is Updated
    # 6. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateType.charging},
        evse={'id': evse_id, 'connector_id': connector_id},
    ))
    assert response is not None, "No TransactionEventResponse"
