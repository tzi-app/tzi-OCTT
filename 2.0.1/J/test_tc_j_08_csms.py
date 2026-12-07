"""
Test case name      Sampled Meter Values - Context Transaction.Begin - EVSE not known
Test case Id        TC_J_08_CSMS
Use case Id(s)      J02
Requirement(s)      J02.FR.19
System under test   CSMS

Requirement Details:
    J02.FR.19: CSMS SHALL respond with TransactionEventResponse.
        Precondition: When CSMS receives a TransactionEventRequest

Description         The Charging Station samples the electrical meter or other sensor/transducer hardware to provide
                    information about its Meter Values. Depending on configuration settings, the Charging Station will
                    send Meter Values.
Purpose             To verify if the CSMS is able to handle a Charging Station sending start sampled Meter Values, when
                    a transaction starts.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State Authorized
2. Execute Reusable State EVConnectedPreSession
    - The TransactionEventRequest contains the MeterValue field.
    - sampledValue.context is Transaction.Begin
3. Execute Reusable State EnergyTransferStarted

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the MeterValue field with sampledValue.context Transaction.Begin is in the
TransactionEventRequest of step 3 (EnergyTransferStarted, chargingState Charging), not in that of step 2. The EVSE is
not known at the start of the transaction, so "The Charging Station SHALL add the measurands for eventType = Started to
the optional meterValue field with context = Transaction.Begin in the TransactionEventRequest(eventType = Updated) that
occurs when charging starts" (E01.FR.17).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of the Authorized state of step 1
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction, not known at its start: steps 2 and 3
                               carry it (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
"""
import asyncio
import os

import pytest

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import ChargingStateEnumType, TransactionEventEnumType, TriggerReasonEnumType

from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import generate_transaction_id, get_basic_auth_headers, now_iso

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']

# The energy register (Wh) of the EVSE's meter when the transaction starts
METER_START = 12000.0


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_j_08(connection):
    """Sampled Meter Values - Context Transaction.Begin - EVSE not known (J02.FR.19).
    J02.FR.19: CSMS SHALL respond with TransactionEventResponse.
        Precondition: When CSMS receives a TransactionEventRequest
    """
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State Authorized, while the EVSE is not known yet:
    #    1. The Test System sends an AuthorizeRequest With idToken.idToken <Configured valid_idtoken_idtoken>,
    #       idToken.type <Configured valid_idtoken_type>
    #    2. The CSMS responds with an AuthorizeResponse
    authorize_response = await cp.send_authorization_request(id_token=VALID_ID_TOKEN, token_type=VALID_ID_TOKEN_TYPE)
    # Tool validation (Authorized) step 2: idTokenInfo.status must be Accepted
    assert authorize_response.id_token_info.status == 'Accepted', \
        f"Authorized step 2: expected AuthorizeResponse idTokenInfo.status Accepted, got " \
        f"{authorize_response.id_token_info.status}"
    #    3. The Test System sends a TransactionEventRequest With triggerReason is Authorized, the idToken, eventType
    #       Started (State is not EVConnectedPreSession; TxStartPoint "EVConnected,Authorized"), and no evse: the EVSE
    #       is not known at the start of the transaction.
    #    4. The CSMS responds with a TransactionEventResponse
    transaction_id = generate_transaction_id()
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.started,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.authorized,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': 'Idle'},   # no EV connected yet (E01.FR.18)
        id_token={'id_token': VALID_ID_TOKEN, 'type': VALID_ID_TOKEN_TYPE},
    ))
    # Tool validation (Authorized) step 4: idTokenInfo.status must be Accepted. The request carries an idToken, so the
    # CSMS SHALL send idTokenInfo with an authorization status (E01.FR.12, E03.FR.02).
    assert response.id_token_info is not None, \
        "Authorized step 4: TransactionEventResponse has no idTokenInfo, which is required when the request has an " \
        "idToken (E01.FR.12)"
    assert response.id_token_info.status == 'Accepted', \
        f"Authorized step 4: expected TransactionEventResponse idTokenInfo.status Accepted, got " \
        f"{response.id_token_info.status}"

    # 2. Execute Reusable State EVConnectedPreSession (State is Authorized: eventType Updated). Its
    #    TransactionEventRequest is the first after the EV connected, with evse.id and evse.connectorId (E01.FR.16).
    #    The Transaction.Begin meter value goes in step 3 (E01.FR.17).
    await ev_connected_pre_session(cp, transaction_id=transaction_id)

    # 3. Execute Reusable State EnergyTransferStarted: EVConnected is true, so part 2:
    #    5. The Test System sends a TransactionEventRequest With triggerReason is ChargingStateChanged,
    #       transactionInfo.chargingState is Charging, eventType is Updated. Charging starts: it contains the MeterValue
    #       field, with sampledValue.context Transaction.Begin (E01.FR.17).
    #    6. The CSMS responds with a TransactionEventResponse
    timestamp = now_iso()
    await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.updated,
        timestamp=timestamp,
        trigger_reason=TriggerReasonEnumType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateEnumType.charging},
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
        meter_value=[{'timestamp': timestamp,
                      'sampled_value': [{'value': METER_START, 'context': 'Transaction.Begin'}]}],
    ))

    await cp.stop_when_quiet(start_task)
