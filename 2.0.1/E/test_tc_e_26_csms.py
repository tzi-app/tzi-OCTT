"""
Test case name      Disconnect cable on EV-side - Suspend transaction
Test case Id        TC_E_26_CSMS
Use case Id(s)      E10
Requirement(s)      E10.FR.01
System under test   CSMS

Requirement Details:
    E10.FR.01: The Connector SHALL remain locked at the Charging Station until the EV Driver presents the IdToken.
        Precondition: If StopTxOnEVSideDisconnect = false AND Cable not permanently attached

Description         The Charging Station can behave in several different ways when the cable is disconnected at the EV
                    side, based on its configuration. This test case tests one of the possible configuration settings.
Purpose             To verify if the CSMS can handle a Charging Station that suspends the transaction when the EV and
                    EVSE are disconnected at the EV side AND is able restart the energy transfer after reconnecting the
                    EV and EVSE.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferSuspended

Main (Test scenario)
1. The Test System sends a TransactionEventRequest With triggerReason is EVCommunicationLost
   transactionInfo.chargingState is Idle eventType is Updated
2. The CSMS responds with a TransactionEventResponse
3. The Test System notifies the CSMS about the current state of the connector.
   Message: StatusNotificationRequest
   - connectorStatus Available
   - evseId <Configured evseId>
   - connectorId <Configured connectorId>
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - component.evse.id <Configured evseId>
   - component.evse.connectorid <Configured connectorId>
   - variable.name "AvailabilityState"
4. The CSMS responds accordingly.
5. The Test System sends a TransactionEventRequest With triggerReason is CablePluggedIn transactionInfo.chargingState is
   EVConnected eventType is Updated
6. The CSMS responds with a TransactionEventResponse
7. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged
   transactionInfo.chargingState is Charging eventType is Updated
8. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the TransactionEventRequest of step 5 also carries evse.id <Configured evseId> and
evse.connectorId <Configured connectorId>: it is the first TransactionEventRequest after the EV is connected again
(E01.FR.16).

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
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction, of steps 3 and 5 (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction, of steps 3 and 5 (default 1)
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
    ConnectorStatusEnumType as ConnectorStatusType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ChargingStateEnumType as ChargingStateType,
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
async def test_tc_e_26(connection):
    """Disconnect cable on EV-side - Suspend transaction (E10.FR.01).
    E10.FR.01: The Connector SHALL remain locked at the Charging Station until the EV Driver presents the IdToken.
        Precondition: If StopTxOnEVSideDisconnect = false AND Cable not permanently attached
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

    # 1. The Test System sends a TransactionEventRequest With triggerReason EVCommunicationLost,
    #    transactionInfo.chargingState Idle, eventType Updated
    # 2. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.idle,
        },
    ))
    assert response is not None, "No TransactionEventResponse"

    # 3. The Test System notifies the CSMS about the current state of the connector: StatusNotificationRequest with
    #    connectorStatus Available, evseId <Configured evseId>, connectorId <Configured connectorId>;
    #    NotifyEventRequest with trigger Delta, actualValue "Available", component.name "Connector", component.evse.id
    #    <Configured evseId>, component.evse.connectorId <Configured connectorId>, variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusType.available, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # 5. The Test System sends a TransactionEventRequest With triggerReason CablePluggedIn,
    #    transactionInfo.chargingState EVConnected, eventType Updated; with the evse, since it is the first
    #    TransactionEventRequest after the EV is connected again (E01.FR.16)
    # 6. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.cable_plugged_in,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.ev_connected,
        },
        evse={'id': EVSE_ID, 'connector_id': CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    # 7. The Test System sends a TransactionEventRequest With triggerReason ChargingStateChanged,
    #    transactionInfo.chargingState Charging, eventType Updated
    # 8. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.charging,
        },
    ))
    assert response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
