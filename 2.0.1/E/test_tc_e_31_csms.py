"""
Test case name      Check Transaction status - Transaction with id ended - with message in queue
Test case Id        TC_E_31_CSMS
Use case Id(s)      E14
Requirement(s)      E14.FR.03,E14.FR.04
System under test   CSMS

Requirement Details:
    E14.FR.03: The Charging Station’s response SHALL have ongoingIndicator = false.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND The transaction with that transactionId has stopped
    E14.FR.04: The Charging Station’s response SHALL have messagesInQueue = true.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND It has transaction-related messages to be delivered about the transaction with that transactionId

Description         The CSMS is able to request the status of a transaction and to find out whether there are queued
                    transaction-related messages, using the GetTransactionStatusRequest message.
Purpose             To verify if the CSMS is able to request the status of queued TransactionEventRequest messages from
                    a specific transaction by sending a GetTransactionStatusRequest with a transactionId. The Test
                    System will respond that there are message(s) queued belonging to an ended transaction with the
                    requested id.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The Test System closes the WebSocket connection.
2. The Test System waits a number of seconds equal to <Configured Transaction duration>, then it will reconnect to the
   CSMS.
3. The Test System sends a StatusNotificationRequest With evseId is <Configured evseId> connectorId is <Configured
   connectorId> connectorStatus is Available
4. The CSMS responds with a StatusNotificationResponse
5. The Test System sends a TransactionEventRequest With eventType is Ended offline is true triggerReason is
   EVCommunicationLost transactionInfo.chargingState is Idle seqNo <Skips two sequence number values>
6. The CSMS responds with a TransactionEventResponse
7. The CSMS sends a GetTransactionStatusRequest
8. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator is false messagesInQueue is true
9. The Test System sends a TransactionEventRequest With triggerReason is StopAuthorized eventType is Updated offline is
   true seqNo <This is the first of the two skipped values>
10. The CSMS responds with a TransactionEventResponse
11. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged
    transactionInfo.chargingState is EVConnected eventType is Updated offline is true seqNo <This is the second of the
    two skipped values>
12. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 5:
Message: GetTransactionStatusRequest
- transactionId <Generated transactionId from Before>

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the TransactionEventRequest of step 9 carries the idToken that ends the authorization
(TransactionEventRequest.idToken "is required ... when the EV Driver ends authorization"; E07.FR.02).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile, at which it connects, and connects again
                               in step 2 (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized, which the CSMS accepts,
                               and of step 9, which ends the authorization (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction and of step 3 (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction and of step 3 (default 1)
    TRANSACTION_DURATION     - <Configured Transaction duration>: the seconds the station is offline (step 2), while it
                               queues the TransactionEventRequests of steps 9, 11 and 5 (default 5)
    The trigger API (call/GetTransactionStatus) asks the CSMS for the GetTransactionStatusRequest of step 7.
"""
import asyncio
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ConnectorStatusEnumType as ConnectorStatusType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ChargingStateEnumType as ChargingStateType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
TRANSACTION_DURATION = int(os.environ['TRANSACTION_DURATION'])


@pytest.mark.asyncio
async def test_tc_e_31():
    """Check Transaction status - ended with message in queue (E14.FR.03, E14.FR.04).
    E14.FR.03: The Charging Station’s response SHALL have ongoingIndicator = false.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND The transaction with that transactionId has stopped
    E14.FR.04: The Charging Station’s response SHALL have messagesInQueue = true.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND It has transaction-related messages to be delivered about the transaction with that transactionId
    """
    # This test manages its own WebSocket because it disconnects and reconnects
    # mid-test to simulate offline queued messages. The conftest fixture cannot handle this.
    headers = get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD)
    ssl_ctx = build_default_ssl_context() if station_url(BASIC_AUTH_CP).startswith('wss://') else None
    ws = await connect_station(
        uri=station_url(BASIC_AUTH_CP),
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    start_task = asyncio.create_task(cp.start())

    try:
        # Before: State is EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
        transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                          evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
        await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                      transaction_id=transaction_id)

        # 1. The Test System closes the WebSocket connection.
        start_task.cancel()
        await ws.close()

        # 2. The Test System waits a number of seconds equal to <Configured Transaction duration>, then it will
        #    reconnect to the CSMS.
        # While offline, the driver stops the authorization, the energy transfer stops and the EV is disconnected,
        # which ends the transaction: the moments of the three TransactionEventRequests that the station queues
        # (steps 9, 11 and 5), in the order of their seqNo. Their timestamps are these moments ("The date and time at
        # which this transaction event occurred"), in the offline period (offline is true, E04.FR.03).
        offline_moments = []
        for _ in range(3):
            await asyncio.sleep(TRANSACTION_DURATION / 4)
            offline_moments.append(now_iso())
        stop_authorized_time, charging_state_changed_time, ended_time = offline_moments
        # Step 9: triggerReason StopAuthorized, eventType Updated, offline true, seqNo <This is the first of the two
        # skipped values>; with the idToken that ends the authorization (E07.FR.02)
        stop_authorized_event = TransactionEvent(
            event_type=TransactionEventType.updated,
            timestamp=stop_authorized_time,
            trigger_reason=TriggerReasonType.stop_authorized,
            seq_no=cp.next_seq_no(),
            transaction_info={'transaction_id': transaction_id},
            id_token={'id_token': VALID_ID_TOKEN, 'type': VALID_ID_TOKEN_TYPE},
            offline=True,
        )
        # Step 11: triggerReason ChargingStateChanged, transactionInfo.chargingState EVConnected, eventType Updated,
        # offline true, seqNo <This is the second of the two skipped values>
        charging_state_changed_event = TransactionEvent(
            event_type=TransactionEventType.updated,
            timestamp=charging_state_changed_time,
            trigger_reason=TriggerReasonType.charging_state_changed,
            seq_no=cp.next_seq_no(),
            transaction_info={
                'transaction_id': transaction_id,
                'charging_state': ChargingStateType.ev_connected,
            },
            offline=True,
        )
        # Step 5: eventType Ended, offline true, triggerReason EVCommunicationLost, transactionInfo.chargingState Idle,
        # seqNo <Skips two sequence number values>: those of steps 9 and 11. The EV Driver stopped the transaction
        # (step 9), so the event has no stoppedReason (E06.FR.09, E07.FR.04).
        ended_event = TransactionEvent(
            event_type=TransactionEventType.ended,
            timestamp=ended_time,
            trigger_reason=TriggerReasonType.ev_communication_lost,
            seq_no=cp.next_seq_no(),
            transaction_info={
                'transaction_id': transaction_id,
                'charging_state': ChargingStateType.idle,
            },
            offline=True,
        )
        await asyncio.sleep(TRANSACTION_DURATION / 4)

        ssl_ctx = build_default_ssl_context() if station_url(BASIC_AUTH_CP).startswith('wss://') else None
        ws = await connect_station(
            uri=station_url(BASIC_AUTH_CP),
            subprotocols=['ocpp2.0.1'],
            extra_headers=headers,
            ssl=ssl_ctx,
        )
        time.sleep(0.5)

        # The same station after the reconnect: its TransactionEventRequests go on with the next seqNo (E04.FR.04)
        seq_no = cp.seq_no
        cp = TziChargePoint(BASIC_AUTH_CP, ws)
        cp.seq_no = seq_no
        # The station has the three queued TransactionEventRequests still to deliver
        for queued_event in (stop_authorized_event, charging_state_changed_event, ended_event):
            cp.queue_transaction_message(queued_event)
        start_task = asyncio.create_task(cp.start())

        # Drain CSMS-initiated messages after reconnection
        await cp.drain_post_boot()

        # 3. The Test System sends a StatusNotificationRequest With evseId <Configured evseId>, connectorId
        #    <Configured connectorId>, connectorStatus Available
        # 4. The CSMS responds with a StatusNotificationResponse
        status_response = await cp.send_status_notification(connector_id=CONNECTOR_ID,
                                                            status=ConnectorStatusType.available, evse_id=EVSE_ID)
        assert status_response is not None, "No StatusNotificationResponse"

        # 5. The Test System sends a TransactionEventRequest With eventType Ended, offline true, triggerReason
        #    EVCommunicationLost, transactionInfo.chargingState Idle, seqNo <Skips two sequence number values>: the
        #    last one it queued
        # 6. The CSMS responds with a TransactionEventResponse
        response = await cp.send_transaction_event_request(ended_event)
        assert response is not None, "No TransactionEventResponse"

        # 7. The CSMS sends a GetTransactionStatusRequest (asked for through the trigger API)
        # 8. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator false, messagesInQueue
        #    true: the transaction has stopped (E14.FR.03), and the requests of steps 9 and 11 are still queued
        #    (E14.FR.04)
        await cp.wait_for_request(cp._received_get_transaction_status,
                                  send_call(BASIC_AUTH_CP, "GetTransactionStatus", {"transactionId": transaction_id}))

        # Tool validation (of the GetTransactionStatusRequest, step 7): transactionId <Generated transactionId from
        # Before>
        assert cp._get_transaction_status_data is not None, "No GetTransactionStatusRequest"
        assert cp._get_transaction_status_data['transaction_id'] == transaction_id, \
            f"Expected GetTransactionStatusRequest.transactionId {transaction_id}, " \
            f"got {cp._get_transaction_status_data['transaction_id']}"

        # 9. The Test System sends a TransactionEventRequest With triggerReason StopAuthorized, eventType Updated,
        #    offline true, seqNo <This is the first of the two skipped values>
        # 10. The CSMS responds with a TransactionEventResponse
        response = await cp.send_transaction_event_request(stop_authorized_event)
        assert response is not None, "No TransactionEventResponse"

        # 11. The Test System sends a TransactionEventRequest With triggerReason ChargingStateChanged,
        #     transactionInfo.chargingState EVConnected, eventType Updated, offline true, seqNo <This is the second of
        #     the two skipped values>
        # 12. The CSMS responds with a TransactionEventResponse
        response = await cp.send_transaction_event_request(charging_state_changed_event)
        assert response is not None, "No TransactionEventResponse"

    except Exception as e:
        pytest.fail(f"Test failed: {e}")
    finally:
        await cp.stop_when_quiet(start_task)
        await ws.close()
