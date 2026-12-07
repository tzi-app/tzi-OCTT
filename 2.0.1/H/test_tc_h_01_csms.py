"""
Test case name      Reserve a specific EVSE - Accepted - Valid idToken
Test case Id        TC_H_01_CSMS
Use case Id(s)      H01(S2), H03
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         The CSMS is able to reserve a specific EVSE for a specific IdToken by sending a ReserveNowRequest
                    containing an evseId.
Purpose             To verify if the CSMS is able to request the Charging Station to reserve a specific EVSE, until the
                    EV Driver with the specified IdToken arrives.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State Reserved for <Configured evseId>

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of the reservation that the Manual Action
                               of Reserved asks for (trigger API: call/ReserveNow), which the state checks
                               (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the Specified evseId of Reserved, the EVSE of the reservation
                               (default 1)
    CONFIGURED_CONNECTOR_ID  - the connector of the EVSE, which the state reports Reserved (default 1)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers
from reusable_states.reserved import reserved

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_h_01(connection):
    """Reserve a specific EVSE - Accepted - Valid idToken."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State Reserved for <Configured evseId>: the Manual Action has the CSMS send a
    #    ReserveNowRequest for the EVSE, the station accepts it and reports the connector Reserved; the state checks
    #    evseId, the omitted connectorType and the idToken of the request
    await reserved(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    await cp.stop_when_quiet(start_task)
