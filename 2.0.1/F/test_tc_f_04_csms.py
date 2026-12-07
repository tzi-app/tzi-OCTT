"""
Test case name      Remote start transaction - Remote start first - Cable plugin timeout
Test case Id        TC_F_04_CSMS
Use case Id(s)      F02, E03
Requirement(s)      E03.FR.04, E03.FR.05
System under test   CSMS

Requirement Details:
    E03.FR.04: (not found in OCPP 2.0.1 Part 2)
    E03.FR.05: The Charging Station SHOULD end the transaction and send a TransactionEventRequest (eventType = Ended, stoppedReason = Timeout, triggerReason = EVConnectionTimeout) to the CSMS.
        Precondition: When the EV Driver does not plug-in the charging cable before the timeout set by the Configuration Variable: EVConnectionTimeOut AND TxStopPoint does not contain ParkingBayOccupancy

Description         OCPP 2.x.x allows an EV driver to either first wait for/trigger a RequestStartTransactionRequest OR
                    connect the EV and EVSE. Both sequences will result in being able to charge.
Purpose             To verify if the CSMS is able to handle a Charging Station that deauthorizes the transaction after
                    the EVConnectionTimeout has been reached.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to request the Charging Station to start a transaction.
1. The CSMS sends a RequestStartTransactionRequest
2. The Test System responds with a RequestStartTransactionResponse
   with status Accepted
   transactionId is omitted.
3. The Test System sends a TransactionEventRequest.
   with triggerReason is RemoteStart
   transactionInfo.remoteStartId is <By Test System generated remoteStartID>
   eventType is Started
4. The CSMS responds with a TransactionEventResponse.
5. The Test System sends a TransactionEventRequest.
   with triggerReason is EVConnectTimeout
   eventType is Updated
6. The CSMS responds with a TransactionEventResponse.
Note(s):
- This step will be executed after the <Configured Transaction Duration> has been reached.

Tool validations
* Step 1:
Message: RequestStartTransactionRequest
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: step 5 ends the transaction: TransactionEventRequest with eventType Ended,
transactionInfo.stoppedReason Timeout and triggerReason EVConnectTimeout, where the test case has eventType Updated. The
TxStopPoint of the general pre-conditions, "EVConnected", does not contain ParkingBayOccupancy, so the Charging Station
SHALL end the transaction (F02.FR.07, E03.FR.05); deauthorizing it with an Updated event is for a TxStopPoint with
ParkingBayOccupancy (F02.FR.08, E03.FR.15).
The TransactionEventRequest of step 3 carries the remoteStartId of the RequestStartTransactionRequest (F02.FR.01,
F02.FR.21), not one that the Test System generates. As the first event of the transaction, it also carries chargingState
Idle: no EV is connected yet (E01.FR.18).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken with which the Manual Action
                               (trigger API: call/RequestStartTransaction, remoteStartId 1) asks the CSMS to start the
                               transaction, which step 1 checks (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - the evseId of the Manual Action, and the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID  - the connector of the transaction (default 1)
    TRANSACTION_DURATION     - <Configured Transaction Duration>: the seconds before step 5 (default 5)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    ReasonEnumType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, generate_transaction_id, now_iso, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
TRANSACTION_DURATION = int(os.environ['TRANSACTION_DURATION'])


@pytest.mark.asyncio
async def test_tc_f_04():
    """Remote start transaction - Remote start first - Cable plugin timeout."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    transaction_id = generate_transaction_id()

    # Manual Action: Trigger the CSMS to request the Charging Station to start a transaction.
    # 1. The CSMS sends a RequestStartTransactionRequest
    # 2. The Test System responds with a RequestStartTransactionResponse with status Accepted, transactionId omitted
    await cp.wait_for_request(cp._received_request_start_transaction, send_call(
        BASIC_AUTH_CP, "RequestStartTransaction", {
            "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
            "remoteStartId": 1,
            "evseId": EVSE_ID,
        }))

    req_data = cp._request_start_transaction_data
    assert req_data is not None
    # Tool validation step 1: idToken.idToken <Configured valid_idtoken_idtoken>, idToken.type <Configured
    # valid_idtoken_type>
    id_token = req_data['id_token']
    assert id_token.get('id_token') == VALID_ID_TOKEN, \
        f"Expected idToken={VALID_ID_TOKEN}, got {id_token.get('id_token')}"
    assert id_token.get('type') == VALID_ID_TOKEN_TYPE, \
        f"Expected idToken.type={VALID_ID_TOKEN_TYPE}, got {id_token.get('type')}"

    remote_start_id = req_data['remote_start_id']
    assert remote_start_id is not None

    # 3. The Test System sends a TransactionEventRequest with triggerReason RemoteStart, eventType Started. Following
    #    the specification, transactionInfo.remoteStartId is the remoteStartId of the RequestStartTransactionRequest
    #    (F02.FR.01, F02.FR.21), and as the first event of the transaction it has chargingState Idle: no EV is
    #    connected yet (E01.FR.18).
    # 4. The CSMS responds with a TransactionEventResponse.
    start_event = TransactionEvent(
        event_type=TransactionEventType.started,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.remote_start,
        seq_no=0,
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.idle,
            'remote_start_id': remote_start_id,
        },
        id_token={
            'id_token': VALID_ID_TOKEN,
            'type': VALID_ID_TOKEN_TYPE,
        },
        evse={
            'id': EVSE_ID,
            'connector_id': CONNECTOR_ID,
        },
    )
    start_response = await cp.send_transaction_event_request(start_event)
    assert start_response is not None

    # Note: step 5 is executed after the <Configured Transaction Duration> has been reached: the EV driver did not plug
    # in the cable within the timeout.
    await asyncio.sleep(TRANSACTION_DURATION)

    # 5. The Test System sends a TransactionEventRequest with triggerReason EVConnectTimeout. Following the
    #    specification, it ends the transaction: eventType Ended, stoppedReason Timeout. TxStopPoint "EVConnected"
    #    does not contain ParkingBayOccupancy (F02.FR.07, E03.FR.05).
    # 6. The CSMS responds with a TransactionEventResponse.
    timeout_event = TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_connect_timeout,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'stopped_reason': ReasonEnumType.timeout,
        },
    )
    timeout_response = await cp.send_transaction_event_request(timeout_event)
    assert timeout_response is not None

    await cp.stop_when_quiet(start_task)
    await ws.close()
