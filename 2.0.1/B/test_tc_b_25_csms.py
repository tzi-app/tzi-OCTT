"""
Test case name      Reset EVSE - Without ongoing transaction
Test case Id        TC_B_25_CSMS
Use case Id(s)      B11
Requirement(s)      B11.FR.04
System under test   CSMS

Requirement Details:
    B11.FR.04: The Charging Station SHALL proceed as described in use case B01 - Cold Boot Charging Station.
        Precondition: B11.FR.03

Description         This test case covers how the CSMS can request the Charging Station to reset an EVSE by sending a
                    ResetRequest without any ongoing transaction. This could for example be necessary if the Charging
                    Station is not functioning correctly.
Purpose             To verify if the CSMS is able to perform the reset mechanism as described at the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to reboot an EVSE with status OnIdle
1. The CSMS sends a ResetRequest
   with status OnIdle
   and evseID <Configured evseId>
2. The Test System responds with a ResetResponse
   with status Accepted

Tool validations
* Step 1:
    Message ResetRequest
    - type OnIdle
    - evseId <Configured evseId>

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
    CONFIGURED_EVSE_ID      - <Configured evseId>, the evseId of the ResetRequest (default 1)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.enums import ResetStatusEnumType

from tzi_charge_point import CONFIGURED_EVSE_ID, TziChargePoint
from trigger import reset
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_25(connection):
    """Reset EVSE - Without ongoing transaction: the CSMS resets <Configured evseId>."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Request the CSMS to reboot an EVSE with status OnIdle
    # 1. The CSMS sends a ResetRequest with status OnIdle and evseID <Configured evseId>
    # 2. The Test System responds with a ResetResponse with status Accepted
    cp._reset_response_status = ResetStatusEnumType.accepted
    await cp.wait_for_request(cp._received_reset, reset(BASIC_AUTH_CP, "OnIdle", evse_id=CONFIGURED_EVSE_ID))

    # Tool validations step 1: type OnIdle, evseId <Configured evseId>
    reset_request = cp._reset_data
    assert reset_request['type'] == 'OnIdle', f"Expected ResetRequest.type OnIdle, got {reset_request['type']}"
    assert reset_request['evse_id'] == CONFIGURED_EVSE_ID, \
        f"Expected ResetRequest.evseId {CONFIGURED_EVSE_ID}, got {reset_request['evse_id']}"

    await cp.stop_when_quiet(start_task)
