"""
Test case name      Set Display Message - Specific transaction - Display message at StartTime
Test case Id        TC_O_27_CSMS
Use case Id(s)      O02
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how the CSMS can be requested to sent an SetDisplayMessageRequest to the
                    charging station. Depending on the given parameters the message shall be displayed a certain way and
                    at a certain moment on the Charging Station. These messages are displayed additionally on a Charging
                    Station and are not part of the firmware.
Purpose             To verify if the CSMS is able to send the request with a startTime for a specific transaction
                    according to the DisplayMessage mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The CSMS sends a SetDisplayMessageRequest
2. The Test System responds with a SetDisplayMessageResponse with status Accepted

Tool validations
* Step 1:
    Message SetDisplayMessageRequest
    - message.state is <omitted>
    - message.startDateTime is <Configured startDateTime>
    - message.endDateTime is <omitted>
    - message.transactionId is <Generated transactionId from Before>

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
    CONFIGURED_DISPLAY_MESSAGE_ID        - the id of the message that the test asks the CSMS to set (default 1)
    CONFIGURED_DISPLAY_MESSAGE_PRIORITY  - its priority (default NormalCycle)
    CONFIGURED_DISPLAY_MESSAGE_FORMAT    - its format (default UTF8)
    <Configured startDateTime> has no setting: it is 60 s after the request to the CSMS, a moment still to come when the
    CSMS sends the message (a fixed date would lie in the past).
"""
import asyncio
import os

import pytest

from display_messages import date_time_from_now, display_message, validate_message
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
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
async def test_tc_o_27(connection):
    """Set Display Message - Specific transaction - Display message at StartTime."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
    transaction_id = await authorized(cp, VALID_IDTOKEN_IDTOKEN, VALID_IDTOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # 1. The CSMS sends a SetDisplayMessageRequest
    # 2. The Test System responds with a SetDisplayMessageResponse with status Accepted
    start_date_time = date_time_from_now(60)
    await cp.wait_for_request(cp._received_set_display_message, send_call(
        BASIC_AUTH_CP, 'SetDisplayMessage',
        {'message': display_message(transactionId=transaction_id, startDateTime=start_date_time)}))
    request = cp._set_display_message_data
    message = request['message']

    # Tool validations step 1: message.state is <omitted>, message.startDateTime is <Configured startDateTime>,
    # message.endDateTime is <omitted>, message.transactionId is <Generated transactionId from Before>
    assert message.get('state') is None, \
        f"SetDisplayMessageRequest.message.state must be omitted, got {message['state']}"
    assert message.get('end_date_time') is None, \
        f"SetDisplayMessageRequest.message.endDateTime must be omitted, got {message['end_date_time']}"
    validate_message(request, priority=None, format=None, start_date_time=start_date_time,
                     transaction_id=transaction_id)

    await cp.stop_when_quiet(start_task)
