"""
Test case name      Authorization through authorization cache - Invalid
Test case Id        TC_C_20_CSMS
Use case Id(s)      C12
Requirement(s)      C12.FR.03
System under test   CSMS

Requirement Details:
    C12.FR.03: The CSMS SHALL check the authorization status of the IdToken when processing this TransactionEventRequest.
        Precondition: C12.FR.02

Description         This test case describes how the EV Driver is authorized to start a transaction while the Charging
                    Station uses Cached IdToken. This enables the EV Driver to Online start a transaction by using the
                    Authorization Cache in which the Charging Station can respond faster, as no AuthorizeRequest is
                    being sent.
Purpose             To verify if the CSMS is able to respond correctly when an idToken, which has status "Invalid" in
                    the charging stations cache but not in the CSMS, is presented according to the mechanism as
                    described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EVConnectedPreSession

Main (Test scenario)
1. The Test System sends a TransactionEventRequest with
   - triggerReason Authorized
   - idToken.idToken <Configured invalid_idtoken_idtoken>
   - idToken.type <Configured invalid_idtoken_type>
   - eventType Updated
2. The CSMS responds with a TransactionEventResponse
Note(s):
- TxStartPoint contains ParkingBayOccupancy

Tool validations
* Step 2:
Message TransactionEventResponse
- idTokenInfo.status Invalid or Unknown

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the CSMS for security profile 1, the station's profile
                               (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that the station verifies the CSMS's server certificate with, at a
                               wss:// address (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    INVALID_ID_TOKEN         - <Configured invalid_idtoken_idtoken>, of step 1: Invalid at the CSMS, or unknown to it
                               (default AABBCC02)
    INVALID_ID_TOKEN_TYPE    - <Configured invalid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of EVConnectedPreSession and step 1 (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of EVConnectedPreSession and step 1 (default 1)
"""

import asyncio
import pytest
import os

from ocpp.v201.enums import (
    AuthorizationStatusEnumType as AuthorizationStatusType,
    TriggerReasonEnumType as TriggerReasonType,
    TransactionEventEnumType as TransactionEventType,
)
from ocpp.v201.call import TransactionEvent
from ocpp.v201.datatypes import IdTokenType
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from utils import get_basic_auth_headers, now_iso, validate_schema

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_c_20(connection):
    token_id = os.environ['INVALID_ID_TOKEN']
    token_type = os.environ['INVALID_ID_TOKEN_TYPE']
    evse_id = CONFIGURED_EVSE_ID
    connector_id = CONFIGURED_CONNECTOR_ID

    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)

    start_task = asyncio.create_task(cp.start())

    # Before: State is EVConnectedPreSession. Its CablePluggedIn event starts the transaction (TxStartPoint
    # "EVConnected,Authorized", E01.FR.02), which step 1 updates. The note "TxStartPoint contains ParkingBayOccupancy"
    # asks for no step of its own.
    transaction_id = await ev_connected_pre_session(cp, evse_id=evse_id, connector_id=connector_id)

    # 1. The Test System sends a TransactionEventRequest with triggerReason Authorized, idToken.idToken <Configured
    #    invalid_idtoken_idtoken>, idToken.type <Configured invalid_idtoken_type>, eventType Updated. The idToken is
    #    in the Authorization Cache, so no AuthorizeRequest comes before it (C12).
    # 2. The CSMS responds with a TransactionEventResponse
    event = TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.authorized,
        seq_no=cp.next_seq_no(),
        transaction_info={
            "transaction_id": transaction_id,
            "charging_state": "EVConnected",
        },
        id_token=IdTokenType(id_token=token_id, type=token_type),
        evse={
            "id": evse_id,
            "connector_id": connector_id
        }
    )
    response = await cp.send_transaction_event_request(event)

    assert response is not None
    assert validate_schema(data=response, schema_file_name='../schema/TransactionEventResponse.json')

    # Tool validation step 2: idTokenInfo.status Invalid or Unknown
    assert response.id_token_info is not None, "TransactionEventResponse has no idTokenInfo"
    assert response.id_token_info.status in [AuthorizationStatusType.invalid, AuthorizationStatusType.unknown], \
        f"Expected idTokenInfo.status Invalid or Unknown, got {response.id_token_info.status}"

    await cp.stop_when_quiet(start_task)
