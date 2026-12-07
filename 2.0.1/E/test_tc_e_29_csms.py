"""
Test case name      Check Transaction status - Transaction with id ongoing - with message in queue
Test case Id        TC_E_29_CSMS
Use case Id(s)      E14
Requirement(s)      E14.FR.02,E14.FR.04
System under test   CSMS

Requirement Details:
    E14.FR.02: The Charging Station’s response SHALL have ongoingIndicator = true.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND The transaction with that transactionId has not stopped yet
    E14.FR.04: The Charging Station’s response SHALL have messagesInQueue = true.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND It has transaction-related messages to be delivered about the transaction with that transactionId

Description         The CSMS is able to request the status of a transaction and to find out whether there are queued
                    transaction-related messages, using the GetTransactionStatusRequest message.
Purpose             To verify if the CSMS is able to request the status of queued TransactionEventRequest messages from
                    a specific transaction by sending a GetTransactionStatusRequest with a transactionId. The Test
                    System will respond that there are message(s) queued belonging to the ongoing transaction with the
                    requested id.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The Test System closes the WebSocket connection.
2. The Test System waits a number of seconds equal to <Configured Transaction Duration>, then it will reconnect to the
   CSMS.
3. The CSMS sends a GetTransactionStatusRequest
4. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator is true messagesInQueue is true
5. The Test System sends a TransactionEventRequest With eventType is Updated meterValues is present. offline is true
6. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 3:
Message: GetTransactionStatusRequest
- transactionId <Generated transactionId from Before>

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile, at which it connects, and connects again
                               in step 2 (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized, which the CSMS accepts
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (EnergyTransferStarted) (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
    TRANSACTION_DURATION     - <Configured Transaction Duration>: the seconds the station is offline (step 2), while it
                               queues the TransactionEventRequest of step 5 (default 5)
    The trigger API (call/GetTransactionStatus) asks the CSMS for the GetTransactionStatusRequest of step 3.
"""
import asyncio
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.datatypes import MeterValueType, SampledValueType
from ocpp.v201.enums import (
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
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
async def test_tc_e_29():
    """Check Transaction status - ongoing with message in queue (E14.FR.02, E14.FR.04).
    E14.FR.02: The Charging Station’s response SHALL have ongoingIndicator = true.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND The transaction with that transactionId has not stopped yet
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
        # While offline, the station takes a meter reading and queues its TransactionEventRequest, the one of step 5:
        # eventType Updated, meterValues present, offline true. The event occurs now, while the station is offline
        # (offline is true, E04.FR.03).
        queued_event_time = now_iso()
        queued_event = TransactionEvent(
            event_type=TransactionEventType.updated,
            timestamp=queued_event_time,
            trigger_reason=TriggerReasonType.meter_value_periodic,
            seq_no=cp.next_seq_no(),
            transaction_info={'transaction_id': transaction_id},
            meter_value=[MeterValueType(
                timestamp=queued_event_time,
                sampled_value=[SampledValueType(value=1.5)],
            )],
            offline=True,
        )

        # 2. The Test System waits a number of seconds equal to <Configured Transaction Duration>, then it will
        #    reconnect to the CSMS.
        await asyncio.sleep(TRANSACTION_DURATION)

        ssl_ctx = build_default_ssl_context() if station_url(BASIC_AUTH_CP).startswith('wss://') else None
        ws = await connect_station(
            uri=station_url(BASIC_AUTH_CP),
            subprotocols=['ocpp2.0.1'],
            extra_headers=headers,
            ssl=ssl_ctx,
        )
        time.sleep(0.5)

        # The same station after the reconnect: its TransactionEventRequests go on with the next seqNo (E04.FR.04,
        # Sequence number generation: "After each TransactionEventRequest Charging Station SHALL increase the seqNo
        # by 1")
        seq_no = cp.seq_no
        cp = TziChargePoint(BASIC_AUTH_CP, ws)
        cp.seq_no = seq_no
        # The station has the queued TransactionEventRequest still to deliver, and the transaction goes on: it answers a
        # GetTransactionStatusRequest about the transaction with ongoingIndicator true (E14.FR.02) and messagesInQueue
        # true (E14.FR.04), as step 4 has it
        cp.queue_transaction_message(queued_event)
        start_task = asyncio.create_task(cp.start())

        # Drain CSMS-initiated messages after reconnection (stale transaction checks, etc.)
        await cp.drain_post_boot()

        # 3. The CSMS sends a GetTransactionStatusRequest (asked for through the trigger API)
        # 4. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator true, messagesInQueue
        #    true
        await cp.wait_for_request(cp._received_get_transaction_status,
                                  send_call(BASIC_AUTH_CP, "GetTransactionStatus", {"transactionId": transaction_id}))

        # Tool validation step 3: transactionId <Generated transactionId from Before>
        assert cp._get_transaction_status_data is not None, "No GetTransactionStatusRequest"
        assert cp._get_transaction_status_data['transaction_id'] == transaction_id, \
            f"Expected GetTransactionStatusRequest.transactionId {transaction_id}, " \
            f"got {cp._get_transaction_status_data['transaction_id']}"

        # 5. The Test System sends a TransactionEventRequest With eventType Updated, meterValues present, offline true:
        #    the one it queued while offline, with the time the event occurred
        # 6. The CSMS responds with a TransactionEventResponse
        response = await cp.send_transaction_event_request(queued_event)
        assert response is not None, "No TransactionEventResponse"

    except Exception as e:
        pytest.fail(f"Test failed: {e}")
    finally:
        await cp.stop_when_quiet(start_task)
        await ws.close()
