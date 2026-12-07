"""
Test case name      Stop transaction options - Deauthorized - timeout
Test case Id        TC_E_39_CSMS
Use case Id(s)      E03, E06
Requirement(s)      E03.FR.04, E03.FR.05, E06.FR.04
System under test   CSMS

Requirement Details:
    E03.FR.04: (not found in OCPP 2.0.1 Part 2)
    E03.FR.05: The Charging Station SHOULD end the transaction and send a TransactionEventRequest (eventType = Ended, stoppedReason = Timeout, triggerReason = EVConnectionTimeout) to the CSMS.
        Precondition: When the EV Driver does not plug-in the charging cable before the timeout set by the Configuration Variable: EVConnectionTimeOut AND TxStopPoint does not contain ParkingBayOccupancy
    E06.FR.04: See use case E05 - Start Transaction - Id not Accepted,
        Precondition: TxStopPoint contains: Authorized AND CSMS returns a non-valid idTokenInfo in a TransactionEventResponse

Description         OCPP 2.x.x allows an EV driver to either first connect the EV and EVSE OR present a form of
                    identification. Both sequences will result in being able to charge.
Purpose             To verify if the CSMS is able to handle a Charging Station that deauthorizes the transaction after
                    the EVConnectionTimeout has expired.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is Authorized

Main (Test scenario)
1. The Test System sends a TransactionEventRequest With triggerReason is EVConnectTimeout transactionInfo.stoppedReason
   is Timeout eventType is Ended
   Note(s):
   - This step will be executed after the <Configured EV connection timeout> expires.
2. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                      - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                  - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                       - the CA certificate that verifies the CSMS's server certificate, at a wss://
                                        address (default certs/ca.pem)
    CP201_SP1                         - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD            - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                    - <Configured valid_idtoken_idtoken>: the idToken of Authorized, which the CSMS
                                        accepts (default AABBCC01)
    VALID_ID_TOKEN_TYPE               - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID                - the EVSE of the transaction (Authorized) (default 1)
    CONFIGURED_CONNECTOR_ID           - the connector of the transaction (Authorized) (default 1)
    CONFIGURED_EV_CONNECTION_TIMEOUT  - <Configured EV connection timeout>: the seconds after Authorized in which no EV
                                        is connected, before step 1 (default 5)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ReasonEnumType as StoppedReasonType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from reusable_states.authorized import authorized

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
CONFIGURED_EV_CONNECTION_TIMEOUT = int(os.environ['CONFIGURED_EV_CONNECTION_TIMEOUT'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_e_39(connection):
    """Stop transaction options - Deauthorized - timeout (E03.FR.04, E03.FR.05, E06.FR.04).
    E03.FR.04: (not found in OCPP 2.0.1 Part 2)
    E03.FR.05: The Charging Station SHOULD end the transaction and send a TransactionEventRequest (eventType = Ended, stoppedReason = Timeout, triggerReason = EVConnectionTimeout) to the CSMS.
        Precondition: When the EV Driver does not plug-in the charging cable before the timeout set by the Configuration Variable: EVConnectionTimeOut AND TxStopPoint does not contain ParkingBayOccupancy
    E06.FR.04: See use case E05 - Start Transaction - Id not Accepted,
        Precondition: TxStopPoint contains: Authorized AND CSMS returns a non-valid idTokenInfo in a TransactionEventResponse
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is Authorized (the Authorized event starts the transaction)
    transaction_id = await authorized(
        cp,
        id_token_id=VALID_ID_TOKEN,
        id_token_type=VALID_ID_TOKEN_TYPE,
        evse_id=EVSE_ID,
        connector_id=CONNECTOR_ID,
    )

    # Note(s): This step will be executed after the <Configured EV connection timeout> expires: the EV is not
    # connected within that time.
    await asyncio.sleep(CONFIGURED_EV_CONNECTION_TIMEOUT)

    # 1. The Test System sends a TransactionEventRequest With triggerReason EVConnectTimeout,
    #    transactionInfo.stoppedReason Timeout, eventType Ended
    # 2. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.ev_connect_timeout,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'stopped_reason': StoppedReasonType.timeout,
        },
    ))
    assert response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
