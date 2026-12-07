"""
Test case name      Clear Display Message - Unknown Key
Test case Id        TC_O_05_CSMS
Use case Id(s)      O05
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how a CSO can remove a specific message, configured via OCPP in a Charging
                    Station.
Purpose             To verify if the CSMS is able to request the Charging Station to clear a message according to the
                    mechanism as described in the OCPP specification.
Prerequisite(s)     If the CSMS supports sending a ClearDisplayMessageRequest with an unknown id.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a ClearDisplayMessageRequest
2. The Test System responds with a ClearDisplayMessageResponse with status Unknown

Tool validations
N/a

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
"""
import asyncio
import os

import pytest
from ocpp.v201.enums import ClearMessageStatusEnumType

from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# The id of a display message that the Test System does not have (it has none: Memory State N/a)
UNKNOWN_MESSAGE_ID = 999


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_o_05(connection):
    """Clear Display Message - Unknown Key."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Prerequisite: If the CSMS supports sending a ClearDisplayMessageRequest with an unknown id.
    # 1. The CSMS sends a ClearDisplayMessageRequest
    # 2. The Test System responds with a ClearDisplayMessageResponse with status Unknown
    cp._clear_display_message_response_status = ClearMessageStatusEnumType.unknown
    await cp.wait_for_request(cp._received_clear_display_message, send_call(
        BASIC_AUTH_CP, 'ClearDisplayMessage', {'id': UNKNOWN_MESSAGE_ID}))

    await cp.stop_when_quiet(start_task)
