"""
Test case name      Stop transaction options - ParkingBayUnoccupied
Test case Id        TC_E_19_CSMS
Use case Id(s)      E06(S1)
Requirement(s)      E06.FR.01
System under test   CSMS

Requirement Details:
    E06.FR.01: The Charging Station SHALL stop the transaction and send a TransactionEventRequest (eventType = Ended) to the CSMS.
        Precondition: TxStopPoint contains: ParkingBayOccupancy AND Parking Bay Detector no longer detects the "EV"

Description         OCPP 2.x.x has a flexible transaction mechanism that allows the transaction start and stop points to
                    be configured differently. This test covers one of the stop options.
Purpose             To verify if the CSMS is able to handle a Charging Station that stops a transaction when the EV left
                    the parking bay.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EVDisconnected

Main (Test scenario)
1. The Test System sends a TransactionEventRequest With triggerReason is EVDeparted transactionInfo.stoppedReason is
   Local eventType is Ended
2. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the Reusable State EVDisconnected ends the transaction (its step 3: eventType Ended,
stoppedReason EVDisconnected), after which step 1 would end it a second time. With TxStopPoint ParkingBayOccupancy the
transaction does not end when the EV is disconnected, but when the EV leaves the parking bay (E06.FR.01; Figure 54,
Transaction locally stopped by IdToken: "else TxStopPoint = ParkingBayOccupancy: TransactionEventRequest(eventType =
Updated, ..., triggerReason = EVCommunicationLost)", then "eventType = Ended, ..., triggerReason = EVDeparted,
stoppedReason = Local"). The test performs EVDisconnected with its step 3 as eventType Updated, triggerReason
EVCommunicationLost and transactionInfo.chargingState Idle, without stoppedReason, and step 1 ends the transaction.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized and StopAuthorized, which
                               the CSMS accepts (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction, which EVDisconnected reports
                               Available (default 1)
    TRANSACTION_DURATION     - <Configured Transaction Duration>, which StopAuthorized waits, in seconds (default 5)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ConnectorStatusEnumType as ConnectorStatusType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ChargingStateEnumType as ChargingStateType,
    ReasonEnumType as StoppedReasonType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.stop_authorized import stop_authorized
from reusable_states.ev_connected_post_session import ev_connected_post_session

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
async def test_tc_e_19(connection):
    """Stop transaction options - ParkingBayUnoccupied (E06.FR.01).
    E06.FR.01: The Charging Station SHALL stop the transaction and send a TransactionEventRequest (eventType = Ended) to the CSMS.
        Precondition: TxStopPoint contains: ParkingBayOccupancy AND Parking Bay Detector no longer detects the "EV"
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EVDisconnected (EVDisconnected executes EVConnectedPostSession first, which executes
    # StopAuthorized, which executes EnergyTransferStarted, which executes Authorized)
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                      evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id)
    await stop_authorized(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                           transaction_id=transaction_id,
                           id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await ev_connected_post_session(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                    transaction_id=transaction_id)

    # EVDisconnected, steps 1-2: StatusNotificationRequest connectorStatus Available, NotifyEventRequest trigger Delta,
    # actualValue Available, component.name Connector, variable.name AvailabilityState
    await cp.send_connector_status(ConnectorStatusType.available, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    # EVDisconnected, steps 3-4, as the specification has them for TxStopPoint ParkingBayOccupancy (Figure 54): the
    # disconnect does not end the transaction (eventType Updated, triggerReason EVCommunicationLost, chargingState Idle,
    # no stoppedReason); leaving the parking bay ends it (step 1)
    ev_comm_lost_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.idle,
        },
    ))
    assert ev_comm_lost_response is not None, "No TransactionEventResponse"

    # 1. The Test System sends a TransactionEventRequest With triggerReason EVDeparted, transactionInfo.stoppedReason
    #    Local, eventType Ended
    # 2. The CSMS responds with a TransactionEventResponse
    end_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_departed,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'stopped_reason': StoppedReasonType.local,
        },
    ))
    assert end_response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
