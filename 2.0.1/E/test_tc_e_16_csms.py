"""
Test case name      Stop transaction options - Deauthorized - Invalid idToken
Test case Id        TC_E_16_CSMS
Use case Id(s)      E06(S3)
Requirement(s)      E06.FR.04,E01.FR.11,E01.FR.12
System under test   CSMS

Requirement Details:
    E06.FR.04: See use case E05 - Start Transaction - Id not Accepted,
        Precondition: TxStopPoint contains: Authorized AND CSMS returns a non-valid idTokenInfo in a TransactionEventResponse
    E01.FR.11: The CSMS SHALL verify the validity of the identifier in TransactionEventRequest.
        Precondition: E01.FR.10
    E01.FR.12: The CSMS SHALL send a TransactionEventResponse that includes in idTokenInfo an authorization status value and the groupIdToken if one exists for the idToken.
        Precondition: E01.FR.11

Description         OCPP 2.x.x has a flexible transaction mechanism that allows the transaction start and stop points to
                    be configured differently. This test covers one of the start options.
Purpose             To verify if the CSMS is able to handle a Charging Station that stops a transaction when the
                    transaction gets deauthorized by the status from the idTokenInfo at a TransactionEventResponse
                    message and it has been configured to do so.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a TransactionEventRequest With triggerReason is Authorized idToken.idToken <Configured
   invalid_idtoken_idtoken> idToken.type <Configured invalid_idtoken_type> eventType is Started
2. The CSMS responds with a TransactionEventResponse
3. The Test System sends a TransactionEventRequest With eventType Ended triggerReason Deauthorized
   transactionInfo.stoppedReason DeAuthorized
4. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 2:
Message: TransactionEventResponse
- idTokenInfo.status must be Invalid or Unknown+

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the TransactionEventRequest of step 1 also carries transactionInfo.chargingState Idle (no
EV is connected): a TransactionEventRequest with eventType Started always has a chargingState, "because the state goes
from non-existent to a value" (E01.FR.18, E02.FR.13 and the clarification of chargingState in Part 2 E, 1.5).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    INVALID_ID_TOKEN         - <Configured invalid_idtoken_idtoken>: the idToken of step 1, which the CSMS answers
                               Invalid or Unknown (default AABBCC02)
    INVALID_ID_TOKEN_TYPE    - <Configured invalid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - the EVSE of the transaction (step 1) (default 1)
    CONFIGURED_CONNECTOR_ID  - the connector of the transaction (step 1) (default 1)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType as ChargingStateType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ReasonEnumType as StoppedReasonType,
    AuthorizationStatusEnumType as AuthorizationStatusType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, generate_transaction_id, now_iso

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
INVALID_ID_TOKEN = os.environ['INVALID_ID_TOKEN']
INVALID_ID_TOKEN_TYPE = os.environ['INVALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_e_16(connection):
    """Stop transaction options - Deauthorized - Invalid idToken (E06.FR.04, E01.FR.11, E01.FR.12).
    E06.FR.04: See use case E05 - Start Transaction - Id not Accepted,
        Precondition: TxStopPoint contains: Authorized AND CSMS returns a non-valid idTokenInfo in a TransactionEventResponse
    E01.FR.11: The CSMS SHALL verify the validity of the identifier in TransactionEventRequest.
        Precondition: E01.FR.10
    E01.FR.12: The CSMS SHALL send a TransactionEventResponse that includes in idTokenInfo an authorization status value and the groupIdToken if one exists for the idToken.
        Precondition: E01.FR.11
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends a TransactionEventRequest With triggerReason Authorized, idToken.idToken <Configured
    #    invalid_idtoken_idtoken>, idToken.type <Configured invalid_idtoken_type>, eventType Started; chargingState
    #    Idle, since a Started event always has a chargingState (E01.FR.18) and no EV is connected
    # 2. The CSMS responds with a TransactionEventResponse
    transaction_id = generate_transaction_id()
    started_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.started,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.authorized,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.idle,
        },
        id_token={
            'id_token': INVALID_ID_TOKEN,
            'type': INVALID_ID_TOKEN_TYPE,
        },
        evse={
            'id': EVSE_ID,
            'connector_id': CONNECTOR_ID,
        },
    ))
    assert started_response is not None, "No TransactionEventResponse"
    # Tool validation step 2: idTokenInfo.status must be Invalid or Unknown
    assert started_response.id_token_info is not None, \
        "TransactionEventResponse has no idTokenInfo, which is required when the request has an idToken (E01.FR.12)"
    assert started_response.id_token_info.status in (
        AuthorizationStatusType.invalid,
        AuthorizationStatusType.unknown,
    ), f"Expected TransactionEventResponse.idTokenInfo.status Invalid or Unknown, got " \
       f"{started_response.id_token_info.status}"

    # 3. The Test System sends a TransactionEventRequest With eventType Ended, triggerReason Deauthorized and
    #    transactionInfo.stoppedReason DeAuthorized
    # 4. The CSMS responds with a TransactionEventResponse
    end_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.deauthorized,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'stopped_reason': StoppedReasonType.de_authorized,
        },
    ))
    assert end_response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
