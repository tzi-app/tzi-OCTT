"""
Test case name      Local start transaction - EV not ready
Test case Id        TC_E_38_CSMS
Use case Id(s)      E03
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         OCPP 2.x.x allows an EV driver to either first connect the EV and EVSE OR present a form of
                    identification. Both sequences will result in being able to charge.
Purpose             To verify if the CSMS is able to handle a Charging Station that reports an EV is not ready to start
                    the energy transfer (yet).
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is Authorized

Main (Test scenario)
1. Execute Reusable State EVConnectedPreSession
2. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged
   transactionInfo.chargingState is SuspendedEV eventType is Updated
3. The CSMS responds with a TransactionEventResponse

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized (the Before state), which
                               the CSMS accepts (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction and of EVConnectedPreSession (step 1)
                               (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of EVConnectedPreSession (step 1) (default 1)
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
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from reusable_states.authorized import authorized
from reusable_states.ev_connected_pre_session import ev_connected_pre_session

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
async def test_tc_e_38(connection):
    """Local start transaction - EV not ready (E03)."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is Authorized (the Authorized event starts the transaction)
    transaction_id = await authorized(
        cp,
        id_token_id=VALID_ID_TOKEN,
        id_token_type=VALID_ID_TOKEN_TYPE,
        evse_id=EVSE_ID,
        connector_id=CONNECTOR_ID,
    )

    # 1. Execute Reusable State EVConnectedPreSession (State is Authorized: eventType Updated of that transaction)
    await ev_connected_pre_session(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID, transaction_id=transaction_id)

    # 2. The Test System sends a TransactionEventRequest With triggerReason ChargingStateChanged,
    #    transactionInfo.chargingState SuspendedEV, eventType Updated
    # 3. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.suspended_ev,
        },
    ))
    assert response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
