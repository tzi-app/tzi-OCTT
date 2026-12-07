"""
Test case name      Set Display Message - Specific transaction - Success
Test case Id        TC_O_06_CSMS
Use case Id(s)      O02
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSO can set a message to be displayed on a Charging Station for a
                    specific transaction. Depending on the given parameters the message shall be displayed a certain way
                    on the Charging Station.
Purpose             To verify if the CSMS is able to send a display message correctly according the mechanism as
                    described in the OCPP specification for a specific transaction.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
Manual Action: Request the CSMS to send a display message for a specific transaction.
1. The CSMS sends a SetDisplayMessageRequest
2. The Test System responds with a SetDisplayMessageResponse with status Accepted
3. Execute Reusable State EVDisconnected

Tool validations
* Step 1:
    Message SetDisplayMessageRequest
    - message.transactionId Same ID as previously returned by the Charging Station AND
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
                                           States Authorized and StopAuthorized), which the CSMS answers Accepted
                                           (default 100000C01)
    VALID_IDTOKEN_TYPE                   - <Configured valid_idtoken_type> (default Central)
    CONFIGURED_EVSE_ID                   - <Configured evseId>, of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID              - <Configured connectorId>, of the transaction (default 1)
    TRANSACTION_DURATION                 - <Configured Transaction Duration>: how long the Reusable State StopAuthorized
                                           of step 3 waits before the station ends the authorization, in seconds
                                           (default 5)
    CONFIGURED_DISPLAY_MESSAGE_ID        - the id of the message that the Manual Action asks for (default 1)
    CONFIGURED_DISPLAY_MESSAGE_PRIORITY  - <Configured Priority>, which step 1 checks (default NormalCycle)
    CONFIGURED_DISPLAY_MESSAGE_FORMAT    - the format of the message (default UTF8)
"""
import asyncio
import os

import pytest

from display_messages import PRIORITY, display_message, validate_message
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.ev_connected_post_session import ev_connected_post_session
from reusable_states.ev_disconnected import ev_disconnected
from reusable_states.stop_authorized import stop_authorized
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_IDTOKEN_IDTOKEN = os.environ['VALID_IDTOKEN_IDTOKEN']
VALID_IDTOKEN_TYPE = os.environ['VALID_IDTOKEN_TYPE']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_06(connection):
    """Set Display Message - Specific transaction - Success."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
    transaction_id = await authorized(cp, VALID_IDTOKEN_IDTOKEN, VALID_IDTOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Manual Action: Request the CSMS to send a display message for a specific transaction.
    # 1. The CSMS sends a SetDisplayMessageRequest
    # 2. The Test System responds with a SetDisplayMessageResponse with status Accepted
    await cp.wait_for_request(cp._received_set_display_message, send_call(
        BASIC_AUTH_CP, 'SetDisplayMessage', {'message': display_message(transactionId=transaction_id)}))

    # Tool validations step 1: message.transactionId Same ID as previously returned by the Charging Station AND
    # message.priority <Configured Priority>
    validate_message(cp._set_display_message_data, priority=PRIORITY, format=None, transaction_id=transaction_id)

    # 3. Execute Reusable State EVDisconnected. State is EnergyTransferStarted, not EVConnectedPostSession:
    #    EVDisconnected first executes EVConnectedPostSession, which first executes StopAuthorized.
    await stop_authorized(cp, transaction_id, VALID_IDTOKEN_IDTOKEN, VALID_IDTOKEN_TYPE)
    await ev_connected_post_session(cp, transaction_id)
    await ev_disconnected(cp, transaction_id)

    await cp.stop_when_quiet(start_task)
