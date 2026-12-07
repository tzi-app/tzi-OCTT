"""
Test case name      Get Variables - multiple values
Test case Id        TC_B_07_CSMS
Use case Id(s)      B06
Requirement(s)      B06.FR.01, B06.FR.02, B06.FR.03
System under test   CSMS

Requirement Details:
    B06.FR.01: The Charging Station SHALL respond with an GetVariablesResponse with an equal (X) number of GetVariableResult elements, one for every GetVariableData element in the GetVariablesRequest.
        Precondition: When the Charging Station receives a GetVariablesRequest with an X number of GetVariableData elements
    B06.FR.02: Every GetVariableResult element in the GetVariablesResponse SHALL contain the same component and variable combination as one of the GetVariableData elements in the GetVariablesRequest.
        Precondition: B06.FR.01
    B06.FR.03: The corresponding GetVariableResult element in the GetVariablesResponse SHALL also contain the same attributeType
        Precondition: B06.FR.02 AND If the GetVariablesRequest contains an attributeType

Description         Get the value of two of the required variables of OCPPCommCtrlr
Purpose             To test getting multiple values using GetVariablesRequest for one of the
                    mandatory component/variable combinations that must exist in the DM implementation.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Manually request CSMS to get data for:
   - OCPPCommCtrlr.OfflineThreshold
   - AuthCtrlr.AuthorizeRemoteStart
2. Test System responds with: GetVariablesResponse

Tool validations
* Step 1:
    Message: GetVariablesRequest with (in arbitrary order)
    getVariableData[0]:
    - attributeType is at least absent or attributeType = Actual, but Target, MinSet, and MaxSet are also allowed
    - variable.name = "OfflineThreshold"
    - component.name = "OCPPCommCtrlr"
    getVariableData[1]:
    - attributeType is at least absent or attributeType = Actual, but Target, MinSet, and MaxSet are also allowed
    - variable.name = "AuthorizeRemoteStart"
    - component.name = "AuthCtrlr"

Post scenario validations:
Manually validate that CSMS has correctly read the requested variables.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity. The station reports OCPPCommCtrlr.OfflineThreshold = 60 and
                              AuthCtrlr.AuthorizeRemoteStart = false (the general pre-condition of the CSMS test cases):
                              the values to look for in the CSMS for the post scenario validation (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
"""

import asyncio
import logging
import os

import pytest

from tzi_charge_point import TziChargePoint
from trigger import get_variables
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# The values the station reports. AuthCtrlr.AuthorizeRemoteStart is false: a general pre-condition of all CSMS test
# cases ("The Configuration variable AuthCtrlr.AuthorizeRemoteStart is false").
REPORTED_VALUES = {
    'OCPPCommCtrlr.OfflineThreshold': '60',
    'AuthCtrlr.AuthorizeRemoteStart': 'false',
}
ATTRIBUTE_TYPES = ('Actual', 'Target', 'MinSet', 'MaxSet')


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_07(connection):
    """Get Variables - multiple values: the CSMS gets OfflineThreshold and AuthorizeRemoteStart in one request."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._get_variables_values = dict(REPORTED_VALUES)
    start_task = asyncio.create_task(cp.start())

    # Manual Action:
    # 1. Manually request CSMS to get data for: - OCPPCommCtrlr.OfflineThreshold - AuthCtrlr.AuthorizeRemoteStart
    # 2. Test System responds with: GetVariablesResponse
    await cp.wait_for_request(cp._received_get_variables, get_variables(BASIC_AUTH_CP, [
        {"component": {"name": "OCPPCommCtrlr"}, "variable": {"name": "OfflineThreshold"}},
        {"component": {"name": "AuthCtrlr"}, "variable": {"name": "AuthorizeRemoteStart"}},
    ]))

    # Tool validations step 1: GetVariablesRequest with, in arbitrary order, getVariableData for
    # OCPPCommCtrlr.OfflineThreshold and for AuthCtrlr.AuthorizeRemoteStart, each with attributeType absent or Actual
    # (Target, MinSet and MaxSet are also allowed)
    get_variable_data = cp._get_variables_data
    assert get_variable_data, "Expected a GetVariablesRequest with getVariableData"
    requested = sorted(f"{item.get('component', {}).get('name')}.{item.get('variable', {}).get('name')}"
                       for item in get_variable_data)
    assert requested == sorted(REPORTED_VALUES), \
        f"Expected getVariableData for {sorted(REPORTED_VALUES)} (in arbitrary order), got {requested}"
    for item in get_variable_data:
        attribute_type = item.get('attribute_type')
        assert attribute_type is None or attribute_type in ATTRIBUTE_TYPES, \
            f"Expected attributeType absent, Actual, Target, MinSet or MaxSet, got {attribute_type} in {item}"

    # Post scenario validation (manual): the CSMS has correctly read the requested variables
    logging.info(f"Post scenario validation (manual): the CSMS read {REPORTED_VALUES}")

    await cp.stop_when_quiet(start_task)
