"""
Test case name      Remote start transaction with charging profile - Success
Test case Id        TC_K_37_CSMS
Use case Id(s)      K05,F01
Requirement(s)      K05.FR.02,F01.FR.08,F01.FR.09,F01.FR.11
System under test   CSMS

Requirement Details:
    K05.FR.02: The Purpose of the ChargingProfile SHALL always be TxProfile.
        Precondition: K05.FR.01
    F01.FR.08: The CSMS MAY include a ChargingProfile in the RequestStartTransactionRequest.
    F01.FR.09: The purpose of this ChargingProfile SHALL be set to TxProfile.
        Precondition: F01.FR.08
    F01.FR.11: The transactionId in the ChargingProfile SHALL NOT be set.
        Precondition: F01.FR.08

Description         The CSMS sets a TxProfile on a specific EVSE inside a RequestStartTransactionRequest message.
Purpose             To verify if the CSMS is able to set a TxProfile on a specific EVSE in a
                    RequestStartTransactionRequest message.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a RequestStartTransactionRequest
2. The Test System responds with a RequestStartTransactionResponse
   With status Accepted
3. The Test System sends a TransactionEventRequest With
   triggerReason RemoteStart
   transactionInfo.remoteStartId is present.
4. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 1:
    Message: RequestStartTransactionRequest
    idToken.idToken <Configured valid idToken>
    idToken.type <Configured valid idToken type>
    evseId <Configured evseId>
    chargingProfile contains:
    chargingProfile.chargingProfilePurpose is TxProfile
    chargingProfile.transactionId is omitted
    chargingProfile.chargingProfileKind is Relative OR Absolute
    If chargingProfileKind is Relative then chargingSchedule.startSchedule must be omitted.
    If chargingProfileKind is Absolute then chargingSchedule.startSchedule must NOT be omitted.

    The received Charging Profile must comply with the requirements defined at part 2 specification.

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the CSMS's server certificate is verified against, at a
                                     wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                 - <Configured valid idToken> (default AABBCC01)
    VALID_ID_TOKEN_TYPE            - <Configured valid idToken type> (default ISO14443)
    CONFIGURED_EVSE_ID             - <Configured evseId> (default 1)
    CONFIGURED_CONNECTOR_ID        - the connector of the transaction (default 1)
    CONFIGURED_CHARGING_PROFILE_ID - the id of the charging profile that the CSMS is asked for (default 1)
    CONFIGURED_STACK_LEVEL         - the stackLevel of the charging profile that the CSMS is asked for (default 0)
    CONFIGURED_CHARGING_RATE_UNIT  - the chargingRateUnit of the charging profile that the CSMS is asked for (default A)
    CONFIGURED_NUMBER_PHASES       - the numberPhases of the charging profile that the CSMS is asked for (default 3)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import TransactionEventEnumType, TriggerReasonEnumType

from smart_charging import charging_profile, validate_part_2_requirements, validate_profile
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, generate_transaction_id, get_basic_auth_headers
from utils import now_iso, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
async def test_tc_k_37():
    """Remote start transaction with charging profile - Success."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a RequestStartTransactionRequest
    # 2. The Test System responds with a RequestStartTransactionResponse With status Accepted
    await cp.wait_for_request(cp._received_request_start_transaction, send_call(cp_id, 'RequestStartTransaction', {
        'idToken': {'idToken': VALID_ID_TOKEN, 'type': VALID_ID_TOKEN_TYPE},
        'remoteStartId': 1,
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxProfile', 'Relative', 6, duration=False),
    }))
    request = cp._request_start_transaction_data

    # Tool validations step 1: idToken.idToken <Configured valid idToken>, idToken.type <Configured valid idToken
    # type>, evseId <Configured evseId>
    id_token = request['id_token']
    assert id_token.get('id_token') == VALID_ID_TOKEN, \
        f"Expected idToken.idToken {VALID_ID_TOKEN}, got {id_token.get('id_token')}"
    assert id_token.get('type') == VALID_ID_TOKEN_TYPE, \
        f"Expected idToken.type {VALID_ID_TOKEN_TYPE}, got {id_token.get('type')}"
    assert request['evse_id'] == EVSE_ID, f"Expected evseId {EVSE_ID}, got {request['evse_id']}"
    # chargingProfile contains: chargingProfilePurpose is TxProfile, chargingProfileKind is Relative OR Absolute
    assert request['charging_profile'] is not None, "The RequestStartTransactionRequest has no chargingProfile"
    validate_profile(request, purpose='TxProfile', kind=('Relative', 'Absolute'), stack_level=None)
    # transactionId is omitted (F01.FR.11); startSchedule omitted if Relative, NOT omitted if Absolute; and the
    # received Charging Profile must comply with the requirements defined at part 2 specification
    validate_part_2_requirements(request['charging_profile'], evse_id=request['evse_id'],
                                 in_request_start_transaction=True)

    # 3. The Test System sends a TransactionEventRequest With triggerReason RemoteStart, transactionInfo.remoteStartId
    #    is present. The remote start authorizes the transaction, which starts (TxStartPoint EVConnected,Authorized),
    #    with the idToken of the RequestStartTransactionRequest (F01.FR.04).
    # 4. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.started,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.remote_start,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': generate_transaction_id(), 'remote_start_id': request['remote_start_id'],
                          'charging_state': 'Idle'},   # no EV connected yet (E01.FR.18)
        id_token={'id_token': id_token['id_token'], 'type': id_token['type']},
        evse={'id': EVSE_ID, 'connector_id': CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
    await ws.close()
