"""
Test case name      Check Transaction status - Transaction with id ongoing - without message in queue
Test case Id        TC_E_30_CSMS
Use case Id(s)      E14
Requirement(s)      E14.FR.02,E14.FR.05
System under test   CSMS

Requirement Details:
    E14.FR.02: The Charging Station’s response SHALL have ongoingIndicator = true.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND The transaction with that transactionId has not stopped yet
    E14.FR.05: The Charging Station’s response SHALL have messagesInQueue = false.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND It has no transaction-related messages to be delivered about the transaction with that transactionId

Description         The CSMS is able to request the status of a transaction and to find out whether there are queued
                    transaction-related messages, using the GetTransactionStatusRequest message.
Purpose             To verify if the CSMS is able to request the status of queued TransactionEventRequest messages from
                    a specific transaction by sending a GetTransactionStatusRequest with a transactionId. The Test
                    System will respond that there is NO message queued belonging to the ongoing transaction with the
                    requested id.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The CSMS sends a GetTransactionStatusRequest
2. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator is true messagesInQueue is false

Tool validations
* Step 1:
Message: GetTransactionStatusRequest
- transactionId must be <Generated transactionId from Before>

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized, which the CSMS accepts
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (EnergyTransferStarted) (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
    The trigger API (call/GetTransactionStatus) asks the CSMS for the GetTransactionStatusRequest of step 1.
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers
from trigger import send_call
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started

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
async def test_tc_e_30(connection):
    """Check Transaction status - ongoing without message in queue (E14.FR.02, E14.FR.05).
    E14.FR.02: The Charging Station’s response SHALL have ongoingIndicator = true.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND The transaction with that transactionId has not stopped yet
    E14.FR.05: The Charging Station’s response SHALL have messagesInQueue = false.
        Precondition: The Charging Station receives a GetTransactionStatusRequest with a transactionId AND It has no transaction-related messages to be delivered about the transaction with that transactionId
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                      evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id)

    # Drain CSMS-initiated messages (stale transaction checks from DB)
    await cp.drain_post_boot()

    # 1. The CSMS sends a GetTransactionStatusRequest (asked for through the trigger API)
    # 2. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator true, messagesInQueue false:
    #    the transaction goes on (E14.FR.02), and the station has queued no messages about it (E14.FR.05)
    await cp.wait_for_request(cp._received_get_transaction_status,
                              send_call(BASIC_AUTH_CP, "GetTransactionStatus", {"transactionId": transaction_id}))

    # Tool validation step 1: transactionId must be <Generated transactionId from Before>
    assert cp._get_transaction_status_data is not None, "No GetTransactionStatusRequest"
    assert cp._get_transaction_status_data['transaction_id'] == transaction_id, \
        f"Expected GetTransactionStatusRequest.transactionId {transaction_id}, " \
        f"got {cp._get_transaction_status_data['transaction_id']}"

    await cp.stop_when_quiet(start_task)
