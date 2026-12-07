"""
Test case name      Reserve a specific EVSE - Configured to Reject
Test case Id        TC_H_22_CSMS
Use case Id(s)      H01
Requirement(s)
System under test   CSMS

Requirement Details:
    N/a

Description         The CSMS is able to reserve a specific EVSE for a specific IdToken by sending a ReserveNowRequest
                    containing an evseId.
Purpose             To verify if the CSMS is able to correctly read the respond from a charging station when it is
                    configured not to accept reservations.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a ReserveNowRequest
2. The Test System responds with a ReserveNowResponse with
   - status Rejected

Tool validations
N/a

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
    VALID_ID_TOKEN          - the idToken of the reservation that the test asks for (trigger API: call/ReserveNow)
                              (default AABBCC01)
    VALID_ID_TOKEN_TYPE     - its type (default ISO14443)
    CONFIGURED_EVSE_ID      - the EVSE of the reservation that the test asks for (default 1)
"""
import asyncio
import os
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import ReserveNowStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from trigger import send_call

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_h_22(connection):
    """Reserve a specific EVSE - Configured to Reject."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    # 2. The Test System responds with a ReserveNowResponse with status Rejected (it is configured not to accept
    #    reservations)
    cp._reserve_now_response_status = ReserveNowStatusEnumType.rejected
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a ReserveNowRequest (asked for through the trigger API, for a specific EVSE)
    # 2. The Test System responds with a ReserveNowResponse with status Rejected
    await cp.wait_for_request(cp._received_reserve_now, send_call(BASIC_AUTH_CP, "ReserveNow", {
        "id": 1,
        "expiryDateTime": now_iso(timedelta(seconds=60)),
        "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
        "evseId": EVSE_ID,
    }))
    assert cp._reserve_now_data is not None, "No ReserveNowRequest"

    await cp.stop_when_quiet(start_task)
