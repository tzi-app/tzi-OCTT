"""
Test case name      Reset Sequence Number - CSMS accepting seqNo = 0 at start of transaction
Test case Id        TC_E_53_CSMS
Use case Id(s)      E01
Requirement(s)      E01.FR.07
System under test   CSMS

Requirement Details:
    E01.FR.07: The Charging Station SHALL set the message’s seqNo field as specified in Sequence Number Generation.
        Precondition: When a TransactionEventRequest has to be created

Description         OCPP 2.0.1 Edition 2 recommends that seqNo starts at 0 for every transaction. CSMS must therefore be
                    robust to a seqNo that is not continuously increasing, but that restarts for new transactions. Since
                    a TransactionEventRequest cannot be rejected, this can only be detected by either the complete
                    absence of a TranactionEventResponse from CSMS or an otherwise misbehaving CSMS.
Purpose             To verify if the CSMS accepts that a new transactions starts with a seqNo = 0.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State EnergyTransferStarted
   Note(s): New transaction will use seqNo 0 for the first TransactionEventRequest.
2. Execute Reusable State EVDisconnected
3. Execute Reusable State EnergyTransferStarted
   Note(s): New transaction will use seqNo 0 for the first TransactionEventRequest.
4. Execute Reusable State EVDisconnected

Tool validations
* Step 1:
CSMS accepts the message TransactionEventRequest with eventType = Started and seqNo = 0 and answers with a
TransactionEventResponse message.
* Step 3:
CSMS accepts the message TransactionEventRequest with eventType = Started and seqNo = 0 and answers with a
TransactionEventResponse message.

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized and StopAuthorized in both
                               transactions, which the CSMS accepts (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of both transactions (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of both transactions (default 1)
    TRANSACTION_DURATION     - <Configured Transaction Duration>, which StopAuthorized waits in steps 2 and 4, in
                               seconds (default 5)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.stop_authorized import stop_authorized
from reusable_states.ev_connected_post_session import ev_connected_post_session
from reusable_states.ev_disconnected import ev_disconnected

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
async def test_tc_e_53(connection):
    """Reset Sequence Number - CSMS accepting seqNo = 0 (E01.FR.07).
    E01.FR.07: The Charging Station SHALL set the message’s seqNo field as specified in Sequence Number Generation.
        Precondition: When a TransactionEventRequest has to be created
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # --- Transaction 1 ---

    # 1. Execute Reusable State EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
    #    Note(s): New transaction will use seqNo 0 for the first TransactionEventRequest.
    #    (next_seq_no() pre-increments, so -1 makes the first call return 0)
    cp.seq_no = -1
    transaction_id_1 = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                        evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id_1)

    # Tool validation step 1: the CSMS answered the Started event with seqNo 0 with a TransactionEventResponse
    # (authorized() fails on a missing answer or a CALLERROR)

    # 2. Execute Reusable State EVDisconnected (EVDisconnected executes EVConnectedPostSession first, which executes
    #    StopAuthorized)
    await stop_authorized(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                          transaction_id=transaction_id_1,
                          id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await ev_connected_post_session(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                    transaction_id=transaction_id_1)
    await ev_disconnected(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                          transaction_id=transaction_id_1)

    # --- Transaction 2 ---

    # 3. Execute Reusable State EnergyTransferStarted (EnergyTransferStarted executes Authorized first)
    #    Note(s): New transaction will use seqNo 0 for the first TransactionEventRequest.
    cp.seq_no = -1
    transaction_id_2 = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                        evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id_2)

    # Tool validation step 3: the CSMS answered the Started event with seqNo 0 with a TransactionEventResponse

    # 4. Execute Reusable State EVDisconnected (EVDisconnected executes EVConnectedPostSession first, which executes
    #    StopAuthorized)
    await stop_authorized(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                          transaction_id=transaction_id_2,
                          id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await ev_connected_post_session(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                    transaction_id=transaction_id_2)
    await ev_disconnected(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                          transaction_id=transaction_id_2)

    await cp.stop_when_quiet(start_task)
