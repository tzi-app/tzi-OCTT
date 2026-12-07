"""
Test case name      Start transaction options - ParkingBayOccupied
Test case Id        TC_E_12_CSMS
Use case Id(s)      E01(S1)
Requirement(s)      E01.FR.01
System under test   CSMS

Requirement Details:
    E01.FR.01: The Charging Station SHALL start a transaction and send a TransactionEventRequest (eventType = Started) to the CSMS.
        Precondition: TxStartPoint contains: ParkingBayOccupancy AND Parking Bay Detector detects an "EV" AND No transaction has started yet

Description         OCPP 2.x.x has a flexible transaction mechanism that allows the transaction start and stop points to
                    be configured differently. This test covers one of the start options.
Purpose             To verify if the CSMS is able to handle a Charging Station that starts a transaction when the EV and
                    EVSE are connected.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a TransactionEventRequest With eventType is Started triggerReason is EVDetected
2. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the TransactionEventRequest of step 1 also carries transactionInfo.chargingState Idle (the
EV is parked, not connected): a TransactionEventRequest with eventType Started always has a chargingState, "because the
state goes from non-existent to a value" (E01.FR.18, E02.FR.13 and the clarification of chargingState in Part 2 E,
1.5).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                              (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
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
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, generate_transaction_id, now_iso

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_e_12(connection):
    """Start transaction options - ParkingBayOccupied (E01.FR.01).
    E01.FR.01: The Charging Station SHALL start a transaction and send a TransactionEventRequest (eventType = Started) to the CSMS.
        Precondition: TxStartPoint contains: ParkingBayOccupancy AND Parking Bay Detector detects an "EV" AND No transaction has started yet
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends a TransactionEventRequest With eventType Started and triggerReason EVDetected;
    #    chargingState Idle, since a Started event always has a chargingState (E01.FR.18) and the EV is not connected
    # 2. The CSMS responds with a TransactionEventResponse
    started_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.started,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_detected,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': generate_transaction_id(),
            'charging_state': ChargingStateType.idle,
        },
    ))
    assert started_response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
