"""
Test case name      Reset Charging Station - With Ongoing Transaction - OnIdle
Test case Id        TC_B_21_CSMS
Use case Id(s)      B12
Requirement(s)      B12.FR.01, B12.FR.03, E07.FR.03
System under test   CSMS

Requirement Details:
    B12.FR.01: The Charging Station SHALL respond with a ResetResponse(Scheduled)
        Precondition: When the Charging Station receives a ResetRequest(OnIdle) AND a transaction is ongoing
    B12.FR.03: The transaction of the Charging Station SHALL be terminated normally, before the reboot, e.g. as in E06 - Stop Transaction.
        Precondition: B12.FR.01 AND If no evseId is supplied
    E07.FR.03: (not found in OCPP 2.0.1 Part 2)

Description         This test case covers how the CSMS can remotely request the Charging Station to reset itself by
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
Manual Action: Request the CSMS to reboot the Charging Station with status OnIdle
1. The CSMS sends a ResetRequest
   with status OnIdle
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
7. The Test System sends a BootNotificationRequest
   with reason ScheduledReset
8. The CSMS responds with a BootNotificationResponse
9. The Test System notifies the CSMS about the current state of all connectors.
   Message: StatusNotificationRequest
   - connectorStatus Available
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - variable.name "AvailabilityState"
10. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ResetRequest
    - type OnIdle
    - evseId must be omitted
* Step 8:
    Message BootNotificationResponse
    - status Accepted

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the CSMS for security profile 1, the station's profile
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - the station's identity. The station reboots by closing its connection and connecting
                                  again (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN              - <Configured valid_idtoken_idtoken>, of the Authorized state and of step 3
                                  (default AABBCC01)
    VALID_ID_TOKEN_TYPE         - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID          - <Configured evseId>, the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID     - <Configured connectorId>, its connector, and the connector of each EVSE that step 9
                                  reports (default 1)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 9 reports: 1 to this number (default 1)
"""

import asyncio
import logging
import os
import time

import pytest
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType,
    ConnectorStatusEnumType,
    ReasonEnumType,
    RegistrationStatusEnumType,
    ResetStatusEnumType,
    TransactionEventEnumType,
    TriggerReasonEnumType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from trigger import reset
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, now_iso, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


async def connect(uri, headers, ssl_ctx):
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)
    return ws


@pytest.mark.asyncio
async def test_tc_b_21():
    """Reset Charging Station - With Ongoing Transaction - OnIdle: the reboot follows the end of the transaction."""
    uri = station_url(BASIC_AUTH_CP)
    headers = get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect(uri, headers, ssl_ctx)

    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (State is not Authorized: Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Manual Action: Request the CSMS to reboot the Charging Station with status OnIdle
    # 1. The CSMS sends a ResetRequest with status OnIdle
    # 2. The Test System responds with a ResetResponse with status Scheduled
    cp._reset_response_status = ResetStatusEnumType.scheduled
    await cp.wait_for_request(cp._received_reset, reset(BASIC_AUTH_CP, "OnIdle"))
    # Tool validations step 1: type OnIdle, evseId must be omitted
    reset_request = cp._reset_data
    assert reset_request['type'] == 'OnIdle', f"Expected ResetRequest.type OnIdle, got {reset_request['type']}"
    assert reset_request['evse_id'] is None, f"Expected ResetRequest.evseId omitted, got {reset_request['evse_id']}"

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

    # The transactions have ended: the station carries out the scheduled reset. It closes its connection and connects
    # again.
    await cp.stop_when_quiet(start_task)
    await ws.close()
    ws = await connect(uri, headers, ssl_ctx)
    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    start_task = asyncio.create_task(cp.start())

    # 7. The Test System sends a BootNotificationRequest with reason ScheduledReset
    # 8. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason='ScheduledReset')
    assert boot_response is not None
    # Tool validations step 8: status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 9. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest with
    #    connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue "Available", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 10. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
    await ws.close()
