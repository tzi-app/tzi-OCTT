"""
Test case name      Stop transaction options - StopAuthorized - Remote
Test case Id        TC_E_21_CSMS
Use case Id(s)      E06(S3) AND F03
Requirement(s)      E06.FR.03,F03.FR.01,F03.FR.09, F03.FR.10
System under test   CSMS

Requirement Details:
    E06.FR.03: The Charging Station SHALL stop the transaction and send a TransactionEventRequest (eventType = Ended) to the CSMS.
        Precondition: TxStopPoint contains: Authorized AND EV Driver is authorized to stop a transaction.
    F03.FR.01: The CSMS SHALL send a RequestStopTransactionRequest to the Charging Station with the transactionId of the transaction.
        Precondition: When the CSMS receives a remote stop transaction trigger (For example when terminating using a smartphone app, exceeding a (non local) prepaid credit.)
    F03.FR.09: The Charging Station SHALL set the triggerReason to inform the CSMS about what triggered the event. What reason to use is described in the description of TriggerReasonEnumType.
        Precondition: When sending a TransactionEventRequest
    F03.FR.10: (not found in OCPP 2.0.1 Part 2)

Description         OCPP 2.x.x has a flexible transaction mechanism that allows the transaction start and stop points to
                    be configured differently. This test covers one of the stop options.
Purpose             To verify if the CSMS is able to handle a Charging Station that stops a transaction when it receives
                    a RequestStopTransactionRequest.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
Manual Action: Trigger the CSMS to request the Charging Station to stop the ongoing transaction.
1. The CSMS sends a RequestStopTransactionRequest
2. The Test System responds with a RequestStopTransactionResponse with status Accepted
3. The Test System sends a TransactionEventRequest. with triggerReason is RemoteStop transactionInfo.stoppedReason is
   Remote eventType is Ended
4. The CSMS responds with a TransactionEventResponse.

Tool validations
* Step 1:
Message: RequestStopTransactionRequest
- transactionId must equal <transactionId provided by the Test System in before state.>

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the TransactionEventRequest of step 3 also carries transactionInfo.chargingState
EVConnected: the remote stop ends the energy transfer while the EV stays connected, and a change of the charging state
is reported (E01.FR.18; Figure 67, Remote Stop Transaction: "chargingState = EVConnected, triggerReason = RemoteStop").

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized, which the CSMS accepts
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (EnergyTransferStarted) (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
    The Manual Action is the trigger API's call/RequestStopTransaction, with the transactionId of the Before state.
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    RequestStartStopStatusEnumType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ReasonEnumType as StoppedReasonType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from trigger import send_call
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_e_21(connection):
    """Stop transaction options - StopAuthorized - Remote (E06.FR.03, F03.FR.01).
    E06.FR.03: The Charging Station SHALL stop the transaction and send a TransactionEventRequest (eventType = Ended) to the CSMS.
        Precondition: TxStopPoint contains: Authorized AND EV Driver is authorized to stop a transaction.
    F03.FR.01: The CSMS SHALL send a RequestStopTransactionRequest to the Charging Station with the transactionId of the transaction.
        Precondition: When the CSMS receives a remote stop transaction trigger (For example when terminating using a smartphone app, exceeding a (non local) prepaid credit.)
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                      evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id)

    # Manual Action: Trigger the CSMS to request the Charging Station to stop the ongoing transaction.
    # 1. The CSMS sends a RequestStopTransactionRequest
    # 2. The Test System responds with a RequestStopTransactionResponse with status Accepted
    cp._request_stop_transaction_response_status = RequestStartStopStatusEnumType.accepted
    await cp.wait_for_request(cp._received_request_stop_transaction,
                              send_call(BASIC_AUTH_CP, "RequestStopTransaction", {"transactionId": transaction_id}))

    # Tool validation step 1: transactionId must equal the transactionId of the Before state
    request = cp._request_stop_transaction_data
    assert request is not None, "No RequestStopTransactionRequest"
    assert request['transaction_id'] == transaction_id, \
        f"Expected RequestStopTransactionRequest.transactionId {transaction_id}, got {request['transaction_id']}"

    # 3. The Test System sends a TransactionEventRequest with triggerReason RemoteStop, transactionInfo.stoppedReason
    #    Remote, eventType Ended; chargingState EVConnected, since the energy transfer stops (E01.FR.18)
    # 4. The CSMS responds with a TransactionEventResponse.
    end_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.remote_stop,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.ev_connected,
            'stopped_reason': StoppedReasonType.remote,
        },
    ))
    assert end_response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
