"""
Test case name      Get Variables - limit to maximum number of values
Test case Id        TC_B_08_CSMS
Use case Id(s)      B06
Requirement(s)      B06.FR.05
System under test   CSMS

Requirement Details:
    B06.FR.05: The CSMS SHALL NOT send more GetVariableData elements in a GetVariablesRequest than reported by the Charging Station via ItemsPerMessageGetVariables.

Description         Do not request more variables than supported by MaxItemsPerMessageGetVariables.
Purpose             To test that CSMS does not request more variables than the Charging Station reported to support in
                    the variable MaxItemsPerMessageGetVariables.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   Configure (using getVariablesRequest) Component.Variable.Instance
                       DeviceDataCtrlr.ItemsPerMessage.GetVariables at value 4.
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Manually request CSMS for 5 variables:
   - DeviceDataCtrlr.ItemsPerMessage[ GetReport ]
   - DeviceDataCtrlr.ItemsPerMessage[ GetVariables ]
   - DeviceDataCtrlr.BytesPerMessage[ GetReport ]
   - DeviceDataCtrlr.BytesPerMessage[ GetVariables ]
   - AuthCtrlr.AuthorizeRemoteStart
2. Test System responds with GetVariablesResponse with with a list of 4 GetVariableResultType items and a
   GetVariableResponse with 1 GetVariableResultType item.

Tool validations
* Step 1:
    Message: GetVariablesRequest for 4 variables and a GetVariablesRequest for 1 variable (in arbritrary order):
    for component.name = "DeviceDataCtrlr"
    - variable.name = "ItemsPerMessage" with variable.instance = "GetReport"
    - variable.name = "ItemsPerMessage" with variable.instance = "GetVariables"
    - variable.name = "BytesPerMessage" with variable.instance = "GetReport"
    - variable.name = "BytesPerMessage" with variable.instance = "GetVariables"
    and for component.name = "AuthCtrlr"
    - variable.name = "AuthorizeRemoteStart"

Post scenario validations:
Test System validates that not more than ItemsPerMessageGetVariables elements are requested in one
GetVariablesRequest message by CSMS.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity. The configuration state is reached with the trigger API
                              (get-variables): the CSMS reads DeviceDataCtrlr.ItemsPerMessage[GetVariables] from the
                              station, which answers 4 (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
"""

import asyncio
import logging
import os

import pytest
from ocpp.routing import on
from ocpp.v201.enums import Action

from tzi_charge_point import TziChargePoint
from trigger import get_variables
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# DeviceDataCtrlr.ItemsPerMessage[GetVariables] of the configuration state
ITEMS_PER_MESSAGE_GET_VARIABLES = 4
# The values the station reports: ItemsPerMessage and BytesPerMessage (for each instance) and
# AuthCtrlr.AuthorizeRemoteStart, which is false (a general pre-condition of all CSMS test cases)
REPORTED_VALUES = {
    'DeviceDataCtrlr.ItemsPerMessage': str(ITEMS_PER_MESSAGE_GET_VARIABLES),
    'DeviceDataCtrlr.BytesPerMessage': '4096',
    'AuthCtrlr.AuthorizeRemoteStart': 'false',
}
# The variables of step 1: (component.name, variable.name, variable.instance)
REQUESTED_VARIABLES = [
    ("DeviceDataCtrlr", "ItemsPerMessage", "GetReport"),
    ("DeviceDataCtrlr", "ItemsPerMessage", "GetVariables"),
    ("DeviceDataCtrlr", "BytesPerMessage", "GetReport"),
    ("DeviceDataCtrlr", "BytesPerMessage", "GetVariables"),
    ("AuthCtrlr", "AuthorizeRemoteStart", None),
]


def get_variable_data(component, variable, instance=None):
    """A GetVariableData element for the trigger API."""
    data = {"component": {"name": component}, "variable": {"name": variable}}
    if instance is not None:
        data["variable"]["instance"] = instance
    return data


def requested_variable(item):
    """(component.name, variable.name, variable.instance) of a GetVariableData element the station received."""
    return (item.get('component', {}).get('name'), item.get('variable', {}).get('name'),
            item.get('variable', {}).get('instance'))


class ChargePointB08(TziChargePoint):
    """Keeps every GetVariablesRequest the station receives: the CSMS sends more than one."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.get_variables_requests = []

    @on(Action.get_variables)
    async def on_get_variables(self, get_variable_data, **kwargs):
        self.get_variables_requests.append(get_variable_data)
        return await super().on_get_variables(get_variable_data, **kwargs)


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_08(connection):
    """Get Variables - limit to maximum number of values: the CSMS splits 5 variables over 4 + 1 requests."""
    cp = ChargePointB08(BASIC_AUTH_CP, connection)
    cp._get_variables_values = dict(REPORTED_VALUES)
    start_task = asyncio.create_task(cp.start())

    # Before: Configuration State: Configure (using getVariablesRequest) DeviceDataCtrlr.ItemsPerMessage.GetVariables
    # at value 4: the CSMS reads it from the station, which answers 4
    await cp.wait_for_request(cp._received_get_variables, get_variables(BASIC_AUTH_CP, [
        get_variable_data("DeviceDataCtrlr", "ItemsPerMessage", "GetVariables"),
    ]))
    read = [requested_variable(item) for request in cp.get_variables_requests for item in request]
    assert ("DeviceDataCtrlr", "ItemsPerMessage", "GetVariables") in read, \
        f"Expected the CSMS to read DeviceDataCtrlr.ItemsPerMessage[GetVariables], it requested {read}"
    cp.get_variables_requests.clear()

    # Manual Action:
    # 1. Manually request CSMS for 5 variables
    # 2. Test System responds with GetVariablesResponse with a list of 4 GetVariableResultType items and a
    #    GetVariableResponse with 1 GetVariableResultType item.
    # The trigger API call returns once the station has answered all the GetVariablesRequests.
    await cp.wait_for_request(cp._received_get_variables, get_variables(
        BASIC_AUTH_CP, [get_variable_data(*variable) for variable in REQUESTED_VARIABLES]))
    requests = cp.get_variables_requests
    batch_sizes = [len(request) for request in requests]

    # Post scenario validation: not more than ItemsPerMessageGetVariables elements are requested in one
    # GetVariablesRequest message (B06.FR.05)
    for size in batch_sizes:
        assert size <= ITEMS_PER_MESSAGE_GET_VARIABLES, \
            f"The CSMS requested {size} variables in one GetVariablesRequest, more than ItemsPerMessageGetVariables " \
            f"{ITEMS_PER_MESSAGE_GET_VARIABLES} (B06.FR.05)"

    # Tool validations step 1: a GetVariablesRequest for 4 variables and a GetVariablesRequest for 1 variable (in
    # arbitrary order), together for the 5 variables of step 1
    assert sorted(batch_sizes) == [1, 4], \
        f"Expected a GetVariablesRequest for 4 variables and one for 1 variable, got requests of sizes {batch_sizes}"
    requested = sorted((requested_variable(item) for request in requests for item in request),
                       key=lambda variable: tuple(part or '' for part in variable))
    expected = sorted(REQUESTED_VARIABLES, key=lambda variable: tuple(part or '' for part in variable))
    assert requested == expected, f"Expected GetVariablesRequests for {expected}, got {requested}"

    logging.info(f"GetVariablesRequests of sizes {batch_sizes} for {expected}")
    await cp.stop_when_quiet(start_task)
