"""
Test case name      Local start transaction - Cable plugin first - Success
Test case Id        TC_E_03_CSMS
Use case Id(s)      E02
Requirement(s)      E02.FR.02
System under test   CSMS

Requirement Details:
    E02.FR.02: The CSMS SHALL send a TransactionEventResponse that includes an authorization status value.
        Precondition: E02.FR.01

Description         OCPP 2.x.x allows an EV driver to either first connect the EV and EVSE OR present a form of
                    identification. Both sequences will result in being able to charge.
Purpose             To verify if the CSMS is able to handle a Charging Station that is able to start a charging session
                    when the EV driver first connects the EV and EVSE, before authorization.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EVConnectedPreSession

Main (Test scenario)
1. Execute Reusable State Authorized
2. Execute Reusable State EnergyTransferStarted

Tool validations
N/a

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of Authorized (step 1), which the CSMS
                               accepts (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction, which EVConnectedPreSession starts
                               (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of EVConnectedPreSession (default 1)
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
from reusable_states.ev_connected_pre_session import ev_connected_pre_session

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
async def test_tc_e_03(connection):
    """Local start transaction - Cable plugin first (E02.FR.02).
    E02.FR.02: The CSMS SHALL send a TransactionEventResponse that includes an authorization status value.
        Precondition: E02.FR.01
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EVConnectedPreSession (the CablePluggedIn event starts the transaction)
    transaction_id = await ev_connected_pre_session(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # 1. Execute Reusable State Authorized (State is EVConnectedPreSession: eventType Updated of that transaction)
    await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                     transaction_id=transaction_id, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # 2. Execute Reusable State EnergyTransferStarted (the EV is connected already: part 2)
    await energy_transfer_started(cp, transaction_id, evse_id=EVSE_ID, connector_id=CONNECTOR_ID, ev_connected=True)

    await cp.stop_when_quiet(start_task)
