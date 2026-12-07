"""
Test case name      Show EV Driver Final Total Cost After Charging
Test case Id        TC_I_02_CSMS
Use case Id(s)      I03
Requirement(s)      I03.FR.02
System under test   CSMS

Requirement Details:
    I03.FR.02: The CSMS SHALL send the total cost of the transaction in the totalCost field of the TransactionEventResponse message.
        Precondition: I03.FR.01 AND When Total Cost is known to the CSMS.

Description         While a transaction is ongoing, the driver wants to know how much the running total cost is, updated
                    at a relevant interval.
Purpose             To verify if the CSMS is able to correctly send the total cost as described in the OCPP
                    specification.
Prerequisite(s)     - N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          - CSMS is configured with a tariff which is based on energy consumed.
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State EVConnectedPreSession
   - The TransactionEventRequest contains the MeterValue field.
   - sampledValue[0].value 1000
   - sampledValue[0].context Transaction.Begin
2. Execute Reusable State Authorized
3. Execute Reusable State EnergyTransferStarted
4. Execute Reusable State StopAuthorized
5. Execute Reusable State EVConnectedPostSession
6. The Test System notifies the CSMS about the current state of the configured connector.
   Message: StatusNotificationRequest
   - connectorStatus Available
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - variable.name "AvailabilityState"
7. The CSMS responds accordingly.
8. The Test System sends a TransactionEventRequest with
   - triggerReason EVCommunicationLost
   - eventType Ended
   - transactionInfo.chargingState Idle
   - transactionInfo.stoppedReason EVDisconnected
   - meterValue[0].sampledValue[0].value 6000
   - meterValue[0].sampledValue[0].context Transaction.End
9. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 9:
    Message TransactionEventResponse
    - totalCost <Not omitted>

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken> (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>, the EVSE of the configured connector (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>, the configured connector (default 1)
    TRANSACTION_DURATION     - <Configured Transaction Duration>, the wait of StopAuthorized, in seconds (default 5)
"""
import asyncio
import os

import pytest
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    ConnectorStatusEnumType,
    ReasonEnumType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.ev_connected_post_session import ev_connected_post_session
from reusable_states.stop_authorized import stop_authorized
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import generate_transaction_id, get_basic_auth_headers, now_iso

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_i_02(connection):
    """Show EV Driver Final Total Cost After Charging."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State EVConnectedPreSession
    #    - The TransactionEventRequest contains the MeterValue field.
    #    - sampledValue[0].value 1000
    #    - sampledValue[0].context Transaction.Begin
    # The state with the MeterValue field, which the reusable state module does not send: the connector status
    # (StatusNotificationRequest and NotifyEventRequest Occupied), then the TransactionEventRequest CablePluggedIn,
    # EVConnected. State is not Authorized, so its eventType is Started: it starts the transaction (E01.FR.02).
    await cp.send_connector_status(ConnectorStatusEnumType.occupied)
    transaction_id = generate_transaction_id()
    timestamp = now_iso()
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.started,
        timestamp=timestamp,
        trigger_reason=TriggerReasonType.cable_plugged_in,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateType.ev_connected},
        meter_value=[{'timestamp': timestamp, 'sampled_value': [{'value': 1000, 'context': 'Transaction.Begin'}]}],
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    # 2. Execute Reusable State Authorized (State is EVConnectedPreSession: eventType Updated)
    await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE, transaction_id=transaction_id)

    # 3. Execute Reusable State EnergyTransferStarted (EVConnected is true: part 2)
    await energy_transfer_started(cp, transaction_id, ev_connected=True)

    # 4. Execute Reusable State StopAuthorized (it waits <Configured Transaction Duration> first)
    await stop_authorized(cp, transaction_id, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)

    # 5. Execute Reusable State EVConnectedPostSession
    await ev_connected_post_session(cp, transaction_id)

    # 6. The Test System notifies the CSMS about the current state of the configured connector.
    #    Message: StatusNotificationRequest - connectorStatus Available
    #    Message: NotifyEventRequest - trigger Delta, actualValue "Available", component.name "Connector",
    #             variable.name "AvailabilityState"
    # 7. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.available)

    # 8. The Test System sends a TransactionEventRequest with triggerReason EVCommunicationLost, eventType Ended,
    #    transactionInfo.chargingState Idle, transactionInfo.stoppedReason EVDisconnected,
    #    meterValue[0].sampledValue[0].value 6000, meterValue[0].sampledValue[0].context Transaction.End
    # 9. The CSMS responds with a TransactionEventResponse
    timestamp = now_iso()
    ended_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=timestamp,
        trigger_reason=TriggerReasonType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.idle,
            'stopped_reason': ReasonEnumType.ev_disconnected,
        },
        meter_value=[{'timestamp': timestamp, 'sampled_value': [{'value': 6000, 'context': 'Transaction.End'}]}],
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
    ))
    assert ended_response is not None, "No TransactionEventResponse"

    # Tool validations step 9: totalCost <Not omitted>
    assert ended_response.total_cost is not None, \
        "The TransactionEventResponse of the Ended event must have a totalCost (I03.FR.02)"

    await cp.stop_when_quiet(start_task)
