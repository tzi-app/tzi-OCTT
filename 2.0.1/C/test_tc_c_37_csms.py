"""
Test case name      Clear Authorization Data in Authorization Cache - Accepted
Test case Id        TC_C_37_CSMS
Use case Id(s)      C11
Requirement(s)      N/a
System under test   CSMS

Description         This test case covers how the Charging Station autonomously stores a record of previously presented
                    identifiers that have been successfully authorized by the CSMS in the Authorization Cache.
                    (Successfully meaning: a response received on a message containing an IdToken)
Purpose             To verify if the CSMS is able to request the Charging Station to clear all identifiers from the
                    Authorization Cache according to the mechanism as described in the OCPP specification.
Prerequisite(s)     - N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a ClearCacheRequest
2. The Test System responds with a ClearCacheResponse with status Accepted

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
    The test makes the CSMS send the ClearCacheRequest through the trigger API (call/ClearCache).
"""

import asyncio
import pytest
import os

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_c_37(connection):
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)

    # The station answers a ClearCacheRequest with status Accepted (the default of TziChargePoint)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a ClearCacheRequest
    # 2. The Test System responds with a ClearCacheResponse with status Accepted
    await cp.wait_for_request(cp._received_clear_cache, send_call(BASIC_AUTH_CP, "ClearCache", {}))

    await cp.stop_when_quiet(start_task)
