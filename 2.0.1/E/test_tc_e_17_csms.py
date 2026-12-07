"""
Test case name      Stop transaction options - Deauthorized - EV side disconnect
Test case Id        TC_E_17_CSMS
Use case Id(s)      E06(S3)
Requirement(s)      E06.FR.04
System under test   CSMS

Requirement Details:
    E06.FR.04: See use case E05 - Start Transaction - Id not Accepted,
        Precondition: TxStopPoint contains: Authorized AND CSMS returns a non-valid idTokenInfo in a TransactionEventResponse

Description         OCPP 2.x.x has a flexible transaction mechanism that allows the transaction start and stop points to
                    be configured differently. This test covers one of the start options.
Purpose             To verify if the CSMS is able to handle a Charging Station that stops a transaction when the
                    transaction gets deauthorized by a connection loss from the EV side and it has been configured to do
                    so.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferSuspended

Main (Test scenario)
1. The Test System sends a TransactionEventRequest triggerReason must be EVCommunicationLost
   transactionInfo.chargingState must be Idle transactionInfo.stoppedReason must be EVDisconnected eventType must be
   Ended
2. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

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
    TRANSACTION_DURATION     - <Configured Transaction Duration>, which EnergyTransferSuspended waits, in seconds
                               (default 5)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ChargingStateEnumType as ChargingStateType,
    ReasonEnumType as StoppedReasonType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.energy_transfer_suspended import energy_transfer_suspended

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
async def test_tc_e_17(connection):
    """Stop transaction options - Deauthorized - EV side disconnect (E06.FR.04).
    E06.FR.04: See use case E05 - Start Transaction - Id not Accepted,
        Precondition: TxStopPoint contains: Authorized AND CSMS returns a non-valid idTokenInfo in a TransactionEventResponse
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferSuspended (EnergyTransferSuspended executes EnergyTransferStarted first, which
    # executes Authorized)
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                      evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id)
    await energy_transfer_suspended(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                     transaction_id=transaction_id)

    # 1. The Test System sends a TransactionEventRequest: triggerReason EVCommunicationLost,
    #    transactionInfo.chargingState Idle, transactionInfo.stoppedReason EVDisconnected, eventType Ended
    # 2. The CSMS responds with a TransactionEventResponse
    end_event = TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.idle,
            'stopped_reason': StoppedReasonType.ev_disconnected,
        },
    )
    end_response = await cp.send_transaction_event_request(end_event)
    assert end_response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
