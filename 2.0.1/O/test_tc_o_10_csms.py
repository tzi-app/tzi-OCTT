"""
Test case name      Set Display Message - Specific transaction - UnknownTransaction
Test case Id        TC_O_10_CSMS
Use case Id(s)      O02
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSMS can attempt to set a DisplayMessage for a transactionId that the
                    CS does not know. The CS will respond with a SetDisplayMessageResponse status of UnknownTransaction.
Purpose             To verify if the CSMS is able to send a display message correctly according the mechanism as
                    described in the OCPP specification for a specific transaction.
Prerequisite(s)     If the CSMS supports sending a SetDisplayMessageRequest with a transactionId for a transaction that
                    does not exist.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
Manual Action: Request the CSMS to send a display message for a specific transaction.
1. The CSMS sends a SetDisplayMessageRequest
2. The Test System responds with a SetDisplayMessageResponse with status UnknownTransaction

Tool validations
* Step 1:
    Message SetDisplayMessageRequest
    - message.transactionId not omit AND
    - message.priority <Configured Priority>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                         - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                     - the address of the CSMS for security profile 1, the station's profile
                                           (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                          - the CA certificate that the station verifies the CSMS's server certificate
                                           with, at a wss:// address (default certs/ca.pem)
    CP201_SP1                            - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD               - the station's Basic Auth password (default test1234test1234)
    VALID_IDTOKEN_IDTOKEN                - <Configured valid_idtoken_idtoken>: the idToken of the transaction (Reusable
                                           State Authorized), which the CSMS answers Accepted (default 100000C01)
    VALID_IDTOKEN_TYPE                   - <Configured valid_idtoken_type> (default Central)
    CONFIGURED_EVSE_ID                   - <Configured evseId>, of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID              - <Configured connectorId>, of the transaction (default 1)
    CONFIGURED_DISPLAY_MESSAGE_ID        - the id of the message that the Manual Action asks for (default 1)
    CONFIGURED_DISPLAY_MESSAGE_PRIORITY  - <Configured Priority>, which step 1 checks (default NormalCycle)
    CONFIGURED_DISPLAY_MESSAGE_FORMAT    - the format of the message (default UTF8)
    The Manual Action asks for a message for a new transactionId, one that the station does not know.
"""
import asyncio
import os

import pytest
from ocpp.v201.enums import DisplayMessageStatusEnumType

from display_messages import PRIORITY, display_message, validate_message
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import generate_transaction_id, get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_IDTOKEN_IDTOKEN = os.environ['VALID_IDTOKEN_IDTOKEN']
VALID_IDTOKEN_TYPE = os.environ['VALID_IDTOKEN_TYPE']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_10(connection):
    """Set Display Message - Specific transaction - UnknownTransaction."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
    transaction_id = await authorized(cp, VALID_IDTOKEN_IDTOKEN, VALID_IDTOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Prerequisite: If the CSMS supports sending a SetDisplayMessageRequest with a transactionId for a transaction
    # that does not exist.
    # Manual Action: Request the CSMS to send a display message for a specific transaction.
    # 1. The CSMS sends a SetDisplayMessageRequest
    # 2. The Test System responds with a SetDisplayMessageResponse with status UnknownTransaction
    unknown_transaction_id = generate_transaction_id()
    cp._set_display_message_response_status = DisplayMessageStatusEnumType.unknown_transaction
    await cp.wait_for_request(cp._received_set_display_message, send_call(
        BASIC_AUTH_CP, 'SetDisplayMessage', {'message': display_message(transactionId=unknown_transaction_id)}))
    request = cp._set_display_message_data

    # Tool validations step 1: message.transactionId not omit AND message.priority <Configured Priority>
    assert request['message'].get('transaction_id') is not None, \
        "SetDisplayMessageRequest.message.transactionId must not be omitted"
    validate_message(request, priority=PRIORITY, format=None)

    await cp.stop_when_quiet(start_task)
