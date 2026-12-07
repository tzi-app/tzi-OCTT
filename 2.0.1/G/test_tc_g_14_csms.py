"""
Test case name      Change Availability Charging Station - With ongoing transaction
Test case Id        TC_G_14_CSMS
Use case Id(s)      G04
Requirement(s)      N/a
System under test   CSMS

Description         This test case covers how the CSMS requests the Charging Station to change the availability of one
                    of the EVSEs from Operative to Inoperative. An EVSE is considered Operative in any status other than
                    Faulted and Unavailable.
Purpose             To verify if the CSMS is able to send a change availability request during a transaction according
                    to the mechanism as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        State is EnergyTransferStarted

Main (Test scenario)
Note(s): Request the CSMS to change the availability of the station to inoperative
1. The CSMS sends a ChangeAvailabilityRequest
2. The Test System responds with a ChangeAvailabilityResponse with
   status Scheduled
3. The Test System notifies the CSMS about the current state of all unoccupied connectors with
   Message: StatusNotificationRequest
   - connectorStatus Unavailable
4. The CSMS responds accordingly.
Note(s): Wait for <Configured Transaction Duration>
5. Execute Reusable State StopAuthorized
6. Execute Reusable State EVConnectedPostSession
7. Execute Reusable State EVDisconnected
8. The Test System notifies the CSMS about the current state of the configured connector with
   Message: StatusNotificationRequest
   - connectorStatus Unavailable
9. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ChangeAvailabilityRequest
    - operationalStatus Inoperative
    - evseId omit
    - connectorId omit

Post scenario validations:
- A respond to report the state of a connector has been received for all connectors.

--- Not part of the official test case ---

Following the specification: in step 7 (EVDisconnected) the station reports the connector Unavailable, not Available
as the state has it: the connector is scheduled to become Unavailable, and then the Charging Station reports
actualValue "Unavailable" when the EV is disconnected (G01.FR.05). Step 8 then reports that state again.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                                  (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN              - <Configured valid_idtoken_idtoken>: the idToken of the Authorized and StopAuthorized
                                  states (default AABBCC01)
    VALID_ID_TOKEN_TYPE         - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID          - <Configured evseId>: the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID     - <Configured connectorId>: the configured connector, of the transaction and of each
                                  other EVSE (default 1)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs: the connectors of the others are the unoccupied connectors of step 3
                                  (default 1, so none)
    TRANSACTION_DURATION        - <Configured Transaction Duration>, which StopAuthorized waits (default 5)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChangeAvailabilityStatusEnumType,
    ChargingStateEnumType,
    ConnectorStatusEnumType,
    ReasonEnumType,
    TransactionEventEnumType,
    TriggerReasonEnumType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.ev_connected_post_session import ev_connected_post_session
from reusable_states.stop_authorized import stop_authorized
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from trigger import send_call
from utils import get_basic_auth_headers, now_iso

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


async def ev_disconnected_unavailable(cp, transaction_id):
    """Reusable State EVDisconnected, with the connector reported Unavailable: it is scheduled to become Unavailable
    (G01.FR.05)."""
    # 1. The Test System notifies the CSMS about the status change of the connector: StatusNotificationRequest and
    #    NotifyEventRequest (trigger Delta, component Connector, variable AvailabilityState), Unavailable
    # 2. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.unavailable, evse_id=CONFIGURED_EVSE_ID,
                                   connector_id=CONFIGURED_CONNECTOR_ID)
    # 3. The Test System sends a TransactionEventRequest With triggerReason is EVCommunicationLost,
    #    transactionInfo.chargingState is Idle, transactionInfo.stoppedReason is EVDisconnected, eventType is Ended
    # 4. The CSMS responds with a TransactionEventResponse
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


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_g_14(connection):
    """Change Availability Charging Station - With ongoing transaction."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (State is not Authorized: Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Note(s): Request the CSMS to change the availability of the station to inoperative
    # 1. The CSMS sends a ChangeAvailabilityRequest
    # 2. The Test System responds with a ChangeAvailabilityResponse with status Scheduled
    cp._change_availability_response_status = ChangeAvailabilityStatusEnumType.scheduled
    await cp.wait_for_request(cp._received_change_availability, send_call(BASIC_AUTH_CP, "ChangeAvailability", {
        "operationalStatus": "Inoperative"}))

    # Tool validations step 1: operationalStatus Inoperative, evseId omit, connectorId omit (no evse)
    request = cp._change_availability_data
    assert request['operational_status'] == 'Inoperative', \
        f"Expected ChangeAvailabilityRequest.operationalStatus Inoperative, got {request['operational_status']}"
    assert request['evse'] is None, f"Expected ChangeAvailabilityRequest.evse omitted, got {request['evse']}"

    # 3. The Test System notifies the CSMS about the current state of all unoccupied connectors with
    #    StatusNotificationRequest connectorStatus Unavailable: per the test case, the connectors of the other EVSEs
    #    (none with one EVSE); the connector of the transaction is occupied
    # 4. The CSMS responds accordingly.
    for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1):
        if evse_id != CONFIGURED_EVSE_ID:
            response = await cp.send_status_notification(CONFIGURED_CONNECTOR_ID, ConnectorStatusEnumType.unavailable,
                                                         evse_id=evse_id)
            assert response is not None, "No StatusNotificationResponse"

    # Note(s): Wait for <Configured Transaction Duration> (StopAuthorized waits it)
    # 5. Execute Reusable State StopAuthorized
    await stop_authorized(cp, transaction_id, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    # 6. Execute Reusable State EVConnectedPostSession
    await ev_connected_post_session(cp, transaction_id)
    # 7. Execute Reusable State EVDisconnected, the connector reported Unavailable (G01.FR.05)
    await ev_disconnected_unavailable(cp, transaction_id)

    # 8. The Test System notifies the CSMS about the current state of the configured connector with
    #    StatusNotificationRequest connectorStatus Unavailable
    # 9. The CSMS responds accordingly. Post scenario validation: the CSMS responded to the report of every connector
    #    (each request of the station above has its response).
    response = await cp.send_status_notification(CONFIGURED_CONNECTOR_ID, ConnectorStatusEnumType.unavailable,
                                                 evse_id=CONFIGURED_EVSE_ID)
    assert response is not None, "No StatusNotificationResponse"

    await cp.stop_when_quiet(start_task)
