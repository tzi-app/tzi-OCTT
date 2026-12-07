"""
Test case name      Stop transaction options - EVDisconnected - EV side (able to charge IEC 61851-1 EV)
Test case Id        TC_E_20_CSMS
Use case Id(s)      E06(S2), E10
Requirement(s)      E06.FR.02
System under test   CSMS

Requirement Details:
    E06.FR.02: The Charging Station SHALL stop the transaction and send a TransactionEventRequest (eventType = Ended) to the CSMS.
        Precondition: TxStopPoint contains: EVConnected AND Connection between Charging Station and EV is lost.

Description         OCPP 2.x.x has a flexible transaction mechanism that allows the transaction start and stop points to
                    be configured differently. This test covers one of the stop options.
Purpose             To verify if the CSMS is able to handle a Charging Station that stops a transaction when the EV and
                    EVSE are disconnected at the EV side.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferSuspended

Main (Test scenario)
1. Execute Reusable State EVDisconnected

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: EVDisconnected is executed from EnergyTransferSuspended without its Before state
EVConnectedPostSession (and the StopAuthorized that one would execute first). The EV is disconnected while the
transaction is authorized: the Charging Station ends the transaction at once, with triggerReason EVCommunicationLost and
stoppedReason EVDisconnected (E06.FR.02; Figure 49, Stop Transaction options - EVConnected; E10), not after a stop of
the authorization that this test case does not have.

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
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction, which EVDisconnected (step 1)
                               reports Available (default 1)
    TRANSACTION_DURATION     - <Configured Transaction Duration>, which EnergyTransferSuspended waits, in seconds
                               (default 5)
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
from reusable_states.energy_transfer_suspended import energy_transfer_suspended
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
async def test_tc_e_20(connection):
    """Stop transaction options - EVDisconnected - EV side IEC 61851-1 (E06.FR.02).
    E06.FR.02: The Charging Station SHALL stop the transaction and send a TransactionEventRequest (eventType = Ended) to the CSMS.
        Precondition: TxStopPoint contains: EVConnected AND Connection between Charging Station and EV is lost.
    """
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferSuspended (EnergyTransferSuspended executes EnergyTransferStarted first, which
    # executes Authorized)
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                                      evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id)
    await energy_transfer_suspended(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                     transaction_id=transaction_id)

    # 1. Execute Reusable State EVDisconnected: from EnergyTransferSuspended, without EVConnectedPostSession and
    #    StopAuthorized first; the EV is disconnected while the transaction is authorized (E06.FR.02, Figure 49)
    await ev_disconnected(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                           transaction_id=transaction_id)

    await cp.stop_when_quiet(start_task)
