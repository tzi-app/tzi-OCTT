"""
Test case name      Reset EVSE - With Ongoing Transaction - Immediate
Test case Id        TC_B_27_CSMS
Use case Id(s)      B12
Requirement(s)      N/a
System under test   CSMS

Description         This test case covers how the CSMS can remotely request the Charging Station to reset an EVSE by
                    sending a ResetRequest during a transaction. When ResetRequest "Immediate" is send the charging
                    stations will try to stop all transactions before rebooting.

                    This could for example be necessary if the Charging Station is not functioning correctly.
Purpose             To verify if the CSMS is able to perform the reset mechanism as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
Manual Action: Request the CSMS to reboot the charging EVSE with status Immediate
1. The CSMS sends a ResetRequest
   with status Immediate
   and evseId <Configured evseId>
2. The Test System responds with a ResetResponse
   with status Accepted
3. The Test System sends a TransactionEventRequest.
   - eventType Ended
   - triggerReason ResetCommand
   - transactionInfo.chargingState EVConnected
   - transactionInfo.stoppedReason ImmediateReset
4. The CSMS responds with a TransactionEventResponse.

Tool validations
* Step 1:
    Message ResetRequest
    - type Immediate
    - evseId <Configured evseId>

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the CSMS for security profile 1, the station's profile
                               (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that the station verifies the CSMS's server certificate with, at a
                               wss:// address (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - the idToken of the Authorized state, <Configured valid_idtoken_idtoken>
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - its type, <Configured valid_idtoken_type> (default ISO14443)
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
async def test_tc_b_27(connection):
    """Reset EVSE - With Ongoing Transaction - Immediate: the station ends the transaction of the EVSE."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (State is not Authorized: Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Manual Action: Request the CSMS to reboot the charging EVSE with status Immediate
    # 1. The CSMS sends a ResetRequest with status Immediate and evseId <Configured evseId>
    # 2. The Test System responds with a ResetResponse with status Accepted
    cp._reset_response_status = ResetStatusEnumType.accepted
    await cp.wait_for_request(cp._received_reset, reset(BASIC_AUTH_CP, "Immediate", evse_id=CONFIGURED_EVSE_ID))
    # Tool validations step 1: type Immediate, evseId <Configured evseId>
    reset_request = cp._reset_data
    assert reset_request['type'] == 'Immediate', f"Expected ResetRequest.type Immediate, got {reset_request['type']}"
    assert reset_request['evse_id'] == CONFIGURED_EVSE_ID, \
        f"Expected ResetRequest.evseId {CONFIGURED_EVSE_ID}, got {reset_request['evse_id']}"

    # 3. The Test System sends a TransactionEventRequest: eventType Ended, triggerReason ResetCommand,
    #    transactionInfo.chargingState EVConnected, transactionInfo.stoppedReason ImmediateReset
    # 4. The CSMS responds with a TransactionEventResponse.
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.reset_command,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateEnumType.ev_connected,
                          'stopped_reason': ReasonEnumType.immediate_reset},
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
