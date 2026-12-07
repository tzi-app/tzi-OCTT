"""
Test case name      Change Availability Charging Station - Inoperative to operative
Test case Id        TC_G_06_CSMS
Use case Id(s)      G04
Requirement(s)      N/a
System under test   CSMS

Description         This test case describes how the CSMS requests the Charging Station to change the availability from
                    inoperative to operative.
                    A Charging Station is considered Operative when it is charging or ready for charging.
                    A Charging Station is considered Inoperative when it does not allow any charging.
Purpose             To verify if the CSMS is able to perform the change availability mechanism as described at the OCPP
                    specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     Charging Station set to Unavailable (Original status was Available)

Main (Test scenario)
Manual Action: Request the CSMS to change the availability of the Charging Station to Inoperative.
1. The CSMS sends a ChangeAvailabilityRequest
2. The Test System responds with a ChangeAvailabilityResponse
   with status Accepted
3. The Test System notifies the CSMS about the current state of all connectors.
   Message: StatusNotificationRequest
   - connectorStatus Available
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - variable.name "AvailabilityState"
4. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ChangeAvailabilityRequest
    - operationalStatus Operative
    - evseId omit
    - connectorId omit

Post scenario validations:
- N/a

--- Not part of the official test case ---

Following the specification: the Manual Action asks the CSMS to change the availability of the Charging Station to
Operative, as the test case name, its description and the tool validation of step 1 (operationalStatus Operative) have
it. The Manual Action text says Inoperative: the state the Before state has set, a request that changes nothing
(G04.FR.04).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                                  (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector the Before state reports Unavailable and step 3 Available
                                  (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.enums import ChangeAvailabilityStatusEnumType, ConnectorStatusEnumType

from reusable_states.unavailable import unavailable
from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_g_06(connection):
    """Change Availability Charging Station - Inoperative to operative."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: Reusable State: Charging Station set to Unavailable (Original status was Available): the state
    # Unavailable for the whole station (ChangeAvailabilityRequest Inoperative without evse, Accepted, all connectors
    # Unavailable)
    await unavailable(cp)

    # Manual Action: Request the CSMS to change the availability of the Charging Station to Operative.
    # 1. The CSMS sends a ChangeAvailabilityRequest
    # 2. The Test System responds with a ChangeAvailabilityResponse with status Accepted
    cp._change_availability_response_status = ChangeAvailabilityStatusEnumType.accepted
    await cp.wait_for_request(cp._received_change_availability, send_call(BASIC_AUTH_CP, "ChangeAvailability", {
        "operationalStatus": "Operative"}))

    # Tool validations step 1: operationalStatus Operative, evseId omit, connectorId omit (no evse)
    request = cp._change_availability_data
    assert request['operational_status'] == 'Operative', \
        f"Expected ChangeAvailabilityRequest.operationalStatus Operative, got {request['operational_status']}"
    assert request['evse'] is None, f"Expected ChangeAvailabilityRequest.evse omitted, got {request['evse']}"

    # 3. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest with
    #    connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue "Available", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
