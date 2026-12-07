"""
Test case name      Get Local List Version - Success
Test case Id        TC_D_08_CSMS
Use case Id(s)      D02
Requirement(s)      N/a
System under test   CSMS

Description         The CSMS can request a Charging Station for the version number of the Local Authorization List by
                    sending a GetLocalListVersionRequest.
Purpose             To verify if the CSMS is able to request the Local Authorization List version according to the
                    mechanism as described in the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to get a Local Authorization list version
1. The CSMS sends a GetLocalListVersionRequest
2. The Test System responds with a GetLocalListVersionResponse with versionNumber <Configured versionNumber>

Tool validations
- N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    LOCAL_LIST_VERSION      - <Configured versionNumber>, which the station answers in step 2 (default 1)
"""
import asyncio
import os

import pytest

from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
LOCAL_LIST_VERSION = int(os.environ['LOCAL_LIST_VERSION'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_d_08(connection):
    """Get Local List Version - Success."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._local_list_version = LOCAL_LIST_VERSION
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Request the CSMS to get a Local Authorization list version
    # 1. The CSMS sends a GetLocalListVersionRequest
    # 2. The Test System responds with a GetLocalListVersionResponse with versionNumber <Configured versionNumber>
    await cp.wait_for_request(cp._received_get_local_list_version, send_call(
        BASIC_AUTH_CP, 'GetLocalListVersion', {}))

    await cp.stop_when_quiet(start_task)
