"""
Test case name      Remote start transaction - Cable plugin first
Test case Id        TC_F_01_CSMS
Use case Id(s)      F01
Requirement(s)      N/a
System under test   CSMS

Description         OCPP 2.x.x allows an EV driver to either first connect the EV and EVSE OR wait for/trigger a
                    RequestStartTransactionRequest. Both sequences will result in being able to charge.
Purpose             To verify if the CSMS is able to handle a Charging Station that is starts a charging session when
                    the EV driver first connects the EV and EVSE, before receiving a RequestStartTransactionRequest
                    message.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EVConnectedPreSession

Main (Test scenario)
Manual Action: Trigger the CSMS to request the Charging Station to start a transaction.
1. The CSMS sends a RequestStartTransactionRequest
2. The Test System responds with a RequestStartTransactionResponse
   with status Accepted
   transactionId is <Generated transactionId>
3. The Test System sends a TransactionEventRequest.
   with triggerReason is RemoteStart
   transactionInfo.remoteStartId is <By CSMS provided remoteStartID>
   eventType is Updated
4. The CSMS responds with a TransactionEventResponse.
5. Execute Reusable State EnergyTransferStarted (State is Authorized and EVConnected = true)

Tool validations
* Step 1:
Message: RequestStartTransactionRequest
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the TransactionEventRequest of step 3 also carries the idToken of the
RequestStartTransactionRequest, which the Charging Station SHALL use in the TransactionEventRequest it sends to the
CSMS (F01.FR.04).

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
    CONFIGURED_EVSE_ID       - <Configured evseId>: the evseId of the Manual Action, and the EVSE of the transaction
                               (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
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
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ChargingStateEnumType as ChargingStateType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from reusable_states.energy_transfer_started import energy_transfer_started

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
async def test_tc_f_01():
    """Remote start transaction - Cable plugin first."""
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

    # Before: State is EVConnectedPreSession. Its CablePluggedIn event starts the transaction (TxStartPoint
    # "EVConnected,Authorized", E01.FR.02), which is not authorized yet.
    transaction_id = await ev_connected_pre_session(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # Manual Action: Trigger the CSMS to request the Charging Station to start a transaction.
    # 1. The CSMS sends a RequestStartTransactionRequest
    # 2. The Test System responds with a RequestStartTransactionResponse with status Accepted, transactionId
    #    <Generated transactionId>: the transaction that was created but not authorized yet (F01.FR.13)
    cp._request_start_transaction_response_transaction_id = transaction_id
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

    # 3. The Test System sends a TransactionEventRequest with triggerReason RemoteStart, transactionInfo.remoteStartId
    #    <By CSMS provided remoteStartID>, eventType Updated. Following the specification, it carries the idToken of the
    #    RequestStartTransactionRequest (F01.FR.04), whose authorization the CSMS checks (F01.FR.02, F01.FR.03).
    # 4. The CSMS responds with a TransactionEventResponse.
    event = TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.remote_start,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'remote_start_id': remote_start_id,
            'charging_state': ChargingStateType.ev_connected,
        },
        id_token=id_token,
        evse={
            'id': EVSE_ID,
            'connector_id': CONNECTOR_ID,
        },
    )
    event_response = await cp.send_transaction_event_request(event)
    assert event_response is not None

    # 5. Execute Reusable State EnergyTransferStarted (State is Authorized and EVConnected = true): only its part 2
    await energy_transfer_started(cp, transaction_id, evse_id=EVSE_ID, connector_id=CONNECTOR_ID, ev_connected=True)

    await cp.stop_when_quiet(start_task)
    await ws.close()
