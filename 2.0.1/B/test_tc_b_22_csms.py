"""
Test case name      Reset Charging Station - With Ongoing Transaction - Immediate
Test case Id        TC_B_22_CSMS
Use case Id(s)      B12
Requirement(s)      N/a
System under test   CSMS

Description         This test case covers how the CSMS can remotely request the Charging Station to reset itself by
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
Manual Action: Request the CSMS to reboot the Charging Station with status Immediate
1. The CSMS sends a ResetRequest
   with status Immediate
2. The Test System responds with a ResetResponse
   with status Accepted
3. The Test System sends a TransactionEventRequest.
   - eventType Ended
   - triggerReason ResetCommand
   - transactionInfo.chargingState EVConnected
   - transactionInfo.stoppedReason ImmediateReset
   - idToken is omitted
4. The CSMS responds with a TransactionEventResponse.
5. The Test System sends a BootNotificationRequest
   with reason RemoteReset
6. The CSMS responds with a BootNotificationResponse
7. The Test System notifies the CSMS about the current state of all connectors.
   For <Configured connectorId>:
   Message: StatusNotificationRequest
   - connectorStatus Occupied
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Occupied"
   - component.name "Connector"
   - variable.name "AvailabilityState"
   For <Other connector(s)>:
   Message: StatusNotificationRequest
   - connectorStatus Available
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - variable.name "AvailabilityState"
8. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ResetRequest
    - type Immediate
    - evseId must be omitted
* Step 6:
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
    VALID_ID_TOKEN              - the idToken of the Authorized state, <Configured valid_idtoken_idtoken>
                                  (default AABBCC01)
    VALID_ID_TOKEN_TYPE         - its type, <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID          - <Configured evseId>, the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID     - <Configured connectorId>, its connector, which step 7 reports Occupied, and the
                                  connector of each other EVSE (default 1)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs, 1 to this number: the connector of each other EVSE is one of the
                                  <Other connector(s)>, which step 7 reports Available (default 1)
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
async def test_tc_b_22():
    """Reset Charging Station - With Ongoing Transaction - Immediate: the station ends the transaction and reboots."""
    uri = station_url(BASIC_AUTH_CP)
    headers = get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect(uri, headers, ssl_ctx)

    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (State is not Authorized: Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Manual Action: Request the CSMS to reboot the Charging Station with status Immediate
    # 1. The CSMS sends a ResetRequest with status Immediate
    # 2. The Test System responds with a ResetResponse with status Accepted
    cp._reset_response_status = ResetStatusEnumType.accepted
    await cp.wait_for_request(cp._received_reset, reset(BASIC_AUTH_CP, "Immediate"))
    # Tool validations step 1: type Immediate, evseId must be omitted
    reset_request = cp._reset_data
    assert reset_request['type'] == 'Immediate', f"Expected ResetRequest.type Immediate, got {reset_request['type']}"
    assert reset_request['evse_id'] is None, f"Expected ResetRequest.evseId omitted, got {reset_request['evse_id']}"

    # 3. The Test System sends a TransactionEventRequest: eventType Ended, triggerReason ResetCommand,
    #    transactionInfo.chargingState EVConnected, transactionInfo.stoppedReason ImmediateReset, idToken is omitted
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

    # The station reboots: it closes its connection and connects again
    await cp.stop_when_quiet(start_task)
    await ws.close()
    ws = await connect(uri, headers, ssl_ctx)
    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    start_task = asyncio.create_task(cp.start())

    # 5. The Test System sends a BootNotificationRequest with reason RemoteReset
    # 6. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason='RemoteReset')
    assert boot_response is not None
    # Tool validations step 6: status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 7. The Test System notifies the CSMS about the current state of all connectors: the EV is still plugged in at
    #    <Configured connectorId> (StatusNotificationRequest and NotifyEventRequest Occupied), the <Other connector(s)>
    #    are Available
    # 8. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available,
                                        other_status={CONFIGURED_EVSE_ID: ConnectorStatusEnumType.occupied})

    await cp.stop_when_quiet(start_task)
    await ws.close()
