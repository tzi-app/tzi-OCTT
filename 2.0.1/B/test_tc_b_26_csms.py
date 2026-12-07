"""
Test case name      Reset EVSE - With Ongoing Transaction - OnIdle
Test case Id        TC_B_26_CSMS
Use case Id(s)      B12
Requirement(s)      B12.FR.07
System under test   CSMS

Requirement Details:
    B12.FR.07: The transaction on the EVSE SHALL be terminated normally, before the reset, e.g. as in E06 - Stop Transaction.
        Precondition: B12.FR.01 AND If an evseId is supplied

Description         This test case covers how the CSMS can remotely request the Charging Station to reset an EVSE by
                    sending a ResetRequest during a transaction. When ResetRequest "OnIdle" is send the charging
                    stations schedules a reboot after all transactions are stopped.

                    This could for example be necessary if the Charging Station is not functioning correctly.
Purpose             To verify if the CSMS is able to perform the reset mechanism as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
Manual Action: Request the CSMS to reboot the charging EVSE with status OnIdle
1. The CSMS sends a ResetRequest
   with status OnIdle
   and evseID <Configured evseId>
2. The Test System responds with a ResetResponse
   with status Scheduled
3. The Test System sends a TransactionEventRequest.
   - eventType Updated
   - triggerReason StopAuthorized
   - transactionInfo.chargingState EVConnected
   - idToken.idToken <Configured valid_idtoken_idtoken>
   - idToken.type <Configured valid_idtoken_type>
4. The CSMS responds with a TransactionEventResponse.
5. The Test System sends a TransactionEventRequest.
   - eventType Ended
   - triggerReason EVCommunicationLost
   - transactionInfo.chargingState Idle
   - transactionInfo.stoppedReason EVDisconnected
6. The CSMS responds with a TransactionEventResponse.

Tool validations
* Step 1:
    Message ResetRequest
    - type OnIdle
    - evseId <Configured evseId>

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>, of the Authorized state and of step 3
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>, the EVSE of the transaction and of the ResetRequest (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>, its connector (default 1)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType,
    ReasonEnumType,
    ResetStatusEnumType,
    TransactionEventEnumType,
    TriggerReasonEnumType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from trigger import reset
from utils import get_basic_auth_headers, now_iso

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_26(connection):
    """Reset EVSE - With Ongoing Transaction - OnIdle: the EVSE reset waits for the end of the transaction."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (State is not Authorized: Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Manual Action: Request the CSMS to reboot the charging EVSE with status OnIdle
    # 1. The CSMS sends a ResetRequest with status OnIdle and evseID <Configured evseId>
    # 2. The Test System responds with a ResetResponse with status Scheduled
    cp._reset_response_status = ResetStatusEnumType.scheduled
    await cp.wait_for_request(cp._received_reset, reset(BASIC_AUTH_CP, "OnIdle", evse_id=CONFIGURED_EVSE_ID))
    # Tool validations step 1: type OnIdle, evseId <Configured evseId>
    reset_request = cp._reset_data
    assert reset_request['type'] == 'OnIdle', f"Expected ResetRequest.type OnIdle, got {reset_request['type']}"
    assert reset_request['evse_id'] == CONFIGURED_EVSE_ID, \
        f"Expected ResetRequest.evseId {CONFIGURED_EVSE_ID}, got {reset_request['evse_id']}"

    # 3. The Test System sends a TransactionEventRequest: eventType Updated, triggerReason StopAuthorized,
    #    transactionInfo.chargingState EVConnected, idToken <Configured valid_idtoken_idtoken> / <Configured
    #    valid_idtoken_type>
    # 4. The CSMS responds with a TransactionEventResponse.
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.stop_authorized,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateEnumType.ev_connected},
        id_token={'id_token': VALID_ID_TOKEN, 'type': VALID_ID_TOKEN_TYPE},
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    # 5. The Test System sends a TransactionEventRequest: eventType Ended, triggerReason EVCommunicationLost,
    #    transactionInfo.chargingState Idle, transactionInfo.stoppedReason EVDisconnected
    # 6. The CSMS responds with a TransactionEventResponse.
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateEnumType.idle,
                          'stopped_reason': ReasonEnumType.ev_disconnected},
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
