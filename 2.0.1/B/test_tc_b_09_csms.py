"""
Test case name      Set Variables - single value
Test case Id        TC_B_09_CSMS
Use case Id(s)      B05
Requirement(s)      B05.FR.01, B05.FR.02, B05.FR.03, B05.FR.10, B05.FR.12
System under test   CSMS

Requirement Details:
    B05.FR.01: The Charging Station SHALL respond with an SetVariablesResponse with an equal (X) number of SetVariableResult elements, one for every SetVariableData element in the SetVariablesRequest.
        Precondition: When the Charging Station receives a SetVariablesRequest with an X number of SetVariableData elements
    B05.FR.02: Every SetVariableResult element in the SetVariablesResponse SHALL contain the same component and variable combination as one of the SetVariableData elements in the SetVariablesRequest.
        Precondition: B05.FR.01
    B05.FR.03: The corresponding SetVariableResult element in the SetVariablesResponse SHALL also contain the same attributeType
        Precondition: B05.FR.02 AND If the SetVariablesRequest contains an attributeType
    B05.FR.10: The Charging Station SHALL set the attributeStatus field in the corresponding SetVariableResult to: Accepted.
        Precondition: When the Charging Station was able to set the given value from the SetVariableData
    B05.FR.12: The corresponding SetVariableResult element in the SetVariablesResponse SHALL contain the attributeType Actual.
        Precondition: When the Charging Station receives a SetVariablesRequest without an attributeType.

Description         Set the value of one of the required variables of OCPPCommCtrlr
Purpose             To test setting a single value using SetVariablesRequest for one of the
                    mandatory component/variable combinations that must exist in the DM implementation.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Manually request CSMS to set data for:
   - OCPPCommCtrlr.OfflineThreshold
2. Test System responds with: SetVariablesResponse

Tool validations
* Step 1:
    Message: SetVariablesRequest with (in arbitraty order):
    setVariableData[1]:
    - variable.name = "OfflineThreshold"
    - component.name = "OCPPCommCtrlr"
    - attributeValue = "123"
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
                              OCPPCommCtrlr.OfflineThreshold to "123", the value of the tool validation
                              (default CP201_SP1)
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

OFFLINE_THRESHOLD = '123'


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_09(connection):
    """Set Variables - single value: the CSMS sets OCPPCommCtrlr.OfflineThreshold."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._set_variables_response_status = SetVariableStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # Manual Action:
    # 1. Manually request CSMS to set data for: - OCPPCommCtrlr.OfflineThreshold
    # 2. Test System responds with: SetVariablesResponse
    await cp.wait_for_request(cp._received_set_variables, set_variables(BASIC_AUTH_CP, [
        {"component": {"name": "OCPPCommCtrlr"}, "variable": {"name": "OfflineThreshold"},
         "attributeValue": OFFLINE_THRESHOLD},
    ]))

    # Tool validations step 1: SetVariablesRequest with setVariableData: variable.name "OfflineThreshold",
    # component.name "OCPPCommCtrlr", attributeValue "123", attributeType absent or Actual
    set_variable_data = cp._set_variables_data
    assert set_variable_data, "Expected a SetVariablesRequest with setVariableData"
    item = set_variable_data[0]
    assert item.get('variable', {}).get('name') == 'OfflineThreshold', \
        f"Expected setVariableData.variable.name OfflineThreshold, got {item.get('variable')}"
    assert item.get('component', {}).get('name') == 'OCPPCommCtrlr', \
        f"Expected setVariableData.component.name OCPPCommCtrlr, got {item.get('component')}"
    assert item.get('attribute_value') == OFFLINE_THRESHOLD, \
        f"Expected setVariableData.attributeValue {OFFLINE_THRESHOLD!r}, got {item.get('attribute_value')!r}"
    attribute_type = item.get('attribute_type')
    assert attribute_type in (None, 'Actual'), \
        f"Expected setVariableData.attributeType absent or Actual, got {attribute_type}"

    # Post scenario validation (manual): the CSMS has correctly set the requested variable
    logging.info(f"Post scenario validation (manual): the CSMS set OCPPCommCtrlr.OfflineThreshold = "
                 f"{OFFLINE_THRESHOLD}")

    await cp.stop_when_quiet(start_task)
