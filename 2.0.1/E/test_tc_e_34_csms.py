"""
Test case name      Check Transaction status - Without transactionId - without message in queue
Test case Id        TC_E_34_CSMS
Use case Id(s)      E14
Requirement(s)      E14.FR.06,E14.FR.08
System under test   CSMS

Requirement Details:
    E14.FR.06: The Charging Station’s response SHALL NOT have ongoingIndicator set.
        Precondition: The Charging Station receives a GetTransactionStatusRequest without a transactionId
    E14.FR.08: The Charging Station’s response SHALL have messagesInQueue = false.
        Precondition: The Charging Station receives a GetTransactionStatusRequest without a transactionId AND It has no transaction-related messages to be delivered

Description         The CSMS is able to request the status of a transaction and to find out whether there are queued
                    transaction-related messages, using the GetTransactionStatusRequest message.
Purpose             To verify if the CSMS is able to request the status of queued TransactionEventRequest messages by
                    sending a GetTransactionStatusRequest without a transactionId. The Test System will respond that
                    there are NO message(s) queued.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a GetTransactionStatusRequest
2. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator is omitted. messagesInQueue is
   false

Tool validations
* Step 1:
Message: GetTransactionStatusRequest
- transactionId must be omitted.

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                              (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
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

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_e_34(connection):
    """Check Transaction status - without transactionId - without message in queue (E14.FR.06, E14.FR.08).
    E14.FR.06: The Charging Station’s response SHALL NOT have ongoingIndicator set.
        Precondition: The Charging Station receives a GetTransactionStatusRequest without a transactionId
    E14.FR.08: The Charging Station’s response SHALL have messagesInQueue = false.
        Precondition: The Charging Station receives a GetTransactionStatusRequest without a transactionId AND It has no transaction-related messages to be delivered
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Drain CSMS-initiated messages (stale transaction checks from DB)
    await cp.drain_post_boot()

    # 1. The CSMS sends a GetTransactionStatusRequest (asked for through the trigger API)
    # 2. The Test System responds with a GetTransactionStatusResponse With ongoingIndicator omitted (E14.FR.06),
    #    messagesInQueue false: the station has queued no messages (E14.FR.08)
    await cp.wait_for_request(cp._received_get_transaction_status,
                              send_call(BASIC_AUTH_CP, "GetTransactionStatus", {}))

    # Tool validation step 1: transactionId must be omitted.
    assert cp._get_transaction_status_data is not None, "No GetTransactionStatusRequest"
    assert cp._get_transaction_status_data['transaction_id'] is None, \
        f"GetTransactionStatusRequest.transactionId must be omitted, " \
        f"got {cp._get_transaction_status_data['transaction_id']}"

    await cp.stop_when_quiet(start_task)
