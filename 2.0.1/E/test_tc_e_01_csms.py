"""
Test case name      Start transaction options - PowerPathClosed
Test case Id        TC_E_01_CSMS
Use case Id(s)      E01(S5)
Requirement(s)      E01.FR.05
System under test   CSMS

Requirement Details:
    E01.FR.05: The Charging Station SHALL start a transaction and send a TransactionEventRequest (eventType = Started) to the CSMS.
        Precondition: TxStartPoint contains: PowerPathClosed AND The EV Driver is authorized AND The Charging Station has connection with the EV AND No transaction has started yet on this EVSE

Description         OCPP 2.x.x has a flexible transaction mechanism that allows the transaction start and stop points to
                    be configured differently. This test covers one of the start options.
Purpose             To verify if the CSMS is able to handle a Charging Station that starts a transaction when the power
                    path has been closed.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends an AuthorizeRequest With idToken.idToken <Configured valid_idtoken_idtoken> idToken.type
   <Configured valid_idtoken_type>
2. The CSMS responds with an AuthorizeResponse
3. The Test System notifies the CSMS about the status change of the connector.
   Message: StatusNotificationRequest
   - connectorStatus is Occupied
   Message: NotifyEventRequest
   - trigger is Delta
   - actualValue is Occupied
   - component.name is Connector
   - variable.name is AvailabilityState
4. The CSMS responds accordingly.
5. The Test System sends a TransactionEventRequest With eventType is Started triggerReason is ChargingStateChanged
   idToken.idToken <Configured valid_idtoken_idtoken> idToken.type <Configured valid_idtoken_type> evse.id is
   <Configured evseId> evse.connectorId is <Configured connectorId> transactionInfo.chargingState is SuspendedEVSE
6. The CSMS responds with a TransactionEventResponse
7. The Test System sends a TransactionEventRequest With eventType is Updated triggerReason is ChargingStateChanged
   transactionInfo.chargingState is Charging
8. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 2:
Message: AuthorizeResponse
- idTokenInfo.status must be Accepted
* Step 6:
Message: TransactionEventResponse
- idTokenInfo.status must be Accepted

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of steps 1 and 5, which the CSMS accepts
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (step 5) and of the connector of step 3
                               (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of steps 3 and 5 (default 1)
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
    AuthorizationStatusEnumType as AuthorizationStatusType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, generate_transaction_id, now_iso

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
async def test_tc_e_01(connection):
    """Start transaction options - PowerPathClosed (E01.FR.05).
    E01.FR.05: The Charging Station SHALL start a transaction and send a TransactionEventRequest (eventType = Started) to the CSMS.
        Precondition: TxStartPoint contains: PowerPathClosed AND The EV Driver is authorized AND The Charging Station has connection with the EV AND No transaction has started yet on this EVSE
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends an AuthorizeRequest With idToken.idToken <Configured valid_idtoken_idtoken>
    #    idToken.type <Configured valid_idtoken_type>
    # 2. The CSMS responds with an AuthorizeResponse
    authorize_response = await cp.send_authorization_request(
        id_token=VALID_ID_TOKEN, token_type=VALID_ID_TOKEN_TYPE
    )
    assert authorize_response is not None, "No AuthorizeResponse"
    # Tool validation step 2: idTokenInfo.status must be Accepted
    assert authorize_response.id_token_info.status == AuthorizationStatusType.accepted, \
        f"Expected AuthorizeResponse.idTokenInfo.status Accepted, got {authorize_response.id_token_info.status}"

    # 3. The Test System notifies the CSMS about the status change of the connector: StatusNotificationRequest with
    #    connectorStatus Occupied, NotifyEventRequest with trigger Delta, actualValue Occupied, component.name
    #    Connector, variable.name AvailabilityState
    # 4. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusType.occupied, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # 5. The Test System sends a TransactionEventRequest With eventType Started, triggerReason ChargingStateChanged,
    #    the idToken, evse.id <Configured evseId>, evse.connectorId <Configured connectorId> and
    #    transactionInfo.chargingState SuspendedEVSE
    # 6. The CSMS responds with a TransactionEventResponse
    transaction_id = generate_transaction_id()
    started_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.started,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.suspended_evse,
        },
        id_token={
            'id_token': VALID_ID_TOKEN,
            'type': VALID_ID_TOKEN_TYPE,
        },
        evse={
            'id': EVSE_ID,
            'connector_id': CONNECTOR_ID,
        },
    ))
    assert started_response is not None, "No TransactionEventResponse"
    # Tool validation step 6: idTokenInfo.status must be Accepted. The request carries an idToken, so the CSMS SHALL
    # send idTokenInfo with an authorization status (E01.FR.12).
    assert started_response.id_token_info is not None, \
        "TransactionEventResponse has no idTokenInfo, which is required when the request has an idToken (E01.FR.12)"
    assert started_response.id_token_info.status == AuthorizationStatusType.accepted, \
        f"Expected TransactionEventResponse.idTokenInfo.status Accepted, got {started_response.id_token_info.status}"

    # 7. The Test System sends a TransactionEventRequest With eventType Updated, triggerReason ChargingStateChanged
    #    and transactionInfo.chargingState Charging
    # 8. The CSMS responds with a TransactionEventResponse
    charging_response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateType.charging,
        },
    ))
    assert charging_response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
