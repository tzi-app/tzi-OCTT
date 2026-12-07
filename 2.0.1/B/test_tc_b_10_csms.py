"""
Test case name      Set Variables - multiple values
Test case Id        TC_B_10_CSMS
Use case Id(s)      B05
Requirement(s)      B05.FR.01, B05.FR.02, B05.FR.03
System under test   CSMS

Requirement Details:
    B05.FR.01: The Charging Station SHALL respond with an SetVariablesResponse with an equal (X) number of SetVariableResult elements, one for every SetVariableData element in the SetVariablesRequest.
        Precondition: When the Charging Station receives a SetVariablesRequest with an X number of SetVariableData elements
    B05.FR.02: Every SetVariableResult element in the SetVariablesResponse SHALL contain the same component and variable combination as one of the SetVariableData elements in the SetVariablesRequest.
        Precondition: B05.FR.01
    B05.FR.03: The corresponding SetVariableResult element in the SetVariablesResponse SHALL also contain the same attributeType
        Precondition: B05.FR.02 AND If the SetVariablesRequest contains an attributeType

Description         Set the value of two of the required variables of OCPPCommCtrlr
Purpose             To test setting multiple values using SetVariablesRequest for one of the
                    mandatory component/variable combinations that must exist in the DM implementation.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Manually request CSMS to set data for:
   - OCPPCommCtrlr.OfflineThreshold
   - AuthCtrlr.AuthorizeRemoteStart+
2. Test System responds with: SetVariablesResponse

Tool validations
* Step 1:
    Message: SetVariablesRequest with (in arbitraty order):
    setVariableData[1]:
    - variable.name = "OfflineThreshold"
    - component.name = "OCPPCommCtrlr"
    - attributeValue = "123"
    - attributeType is absent or attributeType = Actual
    setVariableData[2]:
    - variable.name = "AuthorizeRemoteStart"
    - component.name = "AuthCtrlr"
    - attributeValue = "false"
    - attributeType is absent or attributeType = Actual

Post scenario validations:
Manually validate that CSMS has correctly set the requested variables.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity. The Manual Action asks the CSMS (trigger API set-variables) to set
                              OCPPCommCtrlr.OfflineThreshold to "123" and AuthCtrlr.AuthorizeRemoteStart to "false", the
                              values of the tool validation (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.enums import SetVariableStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import set_variables
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# The values of the tool validation, by component.variable
VALUES = {
    'OCPPCommCtrlr.OfflineThreshold': '123',
    'AuthCtrlr.AuthorizeRemoteStart': 'false',
}


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_10(connection):
    """Set Variables - multiple values: the CSMS sets OfflineThreshold and AuthorizeRemoteStart in one request."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._set_variables_response_status = SetVariableStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # Manual Action:
    # 1. Manually request CSMS to set data for: - OCPPCommCtrlr.OfflineThreshold - AuthCtrlr.AuthorizeRemoteStart
    # 2. Test System responds with: SetVariablesResponse
    await cp.wait_for_request(cp._received_set_variables, set_variables(BASIC_AUTH_CP, [
        {"component": {"name": name.split('.')[0]}, "variable": {"name": name.split('.')[1]}, "attributeValue": value}
        for name, value in VALUES.items()
    ]))

    # Tool validations step 1: SetVariablesRequest with, in arbitrary order, setVariableData for
    # OCPPCommCtrlr.OfflineThreshold with attributeValue "123" and for AuthCtrlr.AuthorizeRemoteStart with
    # attributeValue "false", each with attributeType absent or Actual
    set_variable_data = cp._set_variables_data
    assert set_variable_data, "Expected a SetVariablesRequest with setVariableData"
    requested = {f"{item.get('component', {}).get('name')}.{item.get('variable', {}).get('name')}": item
                 for item in set_variable_data}
    assert len(set_variable_data) == len(VALUES) and sorted(requested) == sorted(VALUES), \
        f"Expected setVariableData for {sorted(VALUES)} (in arbitrary order), got {set_variable_data}"
    for name, value in VALUES.items():
        item = requested[name]
        assert item.get('attribute_value') == value, \
            f"Expected attributeValue {value!r} for {name}, got {item.get('attribute_value')!r}"
        assert item.get('attribute_type') in (None, 'Actual'), \
            f"Expected attributeType absent or Actual for {name}, got {item.get('attribute_type')}"

    # Post scenario validation (manual): the CSMS has correctly set the requested variables
    logging.info(f"Post scenario validation (manual): the CSMS set {VALUES}")

    await cp.stop_when_quiet(start_task)
