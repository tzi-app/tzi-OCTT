"""
Test case name      Change Availability Connector - Operative to inoperative
Test case Id        TC_G_07_CSMS
Use case Id(s)      G03
Requirement(s)      N/a
System under test   CSMS

Description         This test case covers how the CSMS requests the Charging Station to change the availability of one
                    of the Connectors of one EVSE from Operative to Inoperative. A Connector is considered Operative in
                    any status other than Faulted and Unavailable.
Purpose             To verify if the CSMS is able to perform the change availability mechanism as described at the OCPP
                    specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to change the availability of a Connector to Inoperative.
1. The CSMS sends a ChangeAvailabilityRequest
2. The Test System responds with a ChangeAvailabilityResponse
   with status Accepted
3. The Test System notifies the CSMS about the current state of the connector.
   Message: StatusNotificationRequest
   - connectorStatus Unavailable
   - evseId <Configured evseId>
   - connectorId <Configured connectorId>
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Unavailable"
   - component.name "Connector"
   - component.evse.id <Configured evseId>
   - component.evse.connectorid <Configured connectorId>
   - variable.name "AvailabilityState"
4. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ChangeAvailabilityRequest
    - operationalStatus Inoperative
    - evse.id <Configured evseId>
    - evse.connectorId <Configured connectorId>

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the evse.id of the ChangeAvailabilityRequest that the Manual Action
                               asks for (trigger API: call/ChangeAvailability, Inoperative), which step 1 checks
                               (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: its evse.connectorId, which step 1 checks, and the connector
                               that step 3 reports Unavailable (default 1)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.enums import ChangeAvailabilityStatusEnumType, ConnectorStatusEnumType

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from trigger import send_call
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_g_07(connection):
    """Change Availability Connector - Operative to inoperative."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Request the CSMS to change the availability of a Connector to Inoperative.
    # 1. The CSMS sends a ChangeAvailabilityRequest
    # 2. The Test System responds with a ChangeAvailabilityResponse with status Accepted
    cp._change_availability_response_status = ChangeAvailabilityStatusEnumType.accepted
    await cp.wait_for_request(cp._received_change_availability, send_call(BASIC_AUTH_CP, "ChangeAvailability", {
        "operationalStatus": "Inoperative",
        "evse": {"id": CONFIGURED_EVSE_ID, "connectorId": CONFIGURED_CONNECTOR_ID}}))

    # Tool validations step 1: operationalStatus Inoperative, evse.id <Configured evseId>, evse.connectorId
    # <Configured connectorId>
    request = cp._change_availability_data
    assert request['operational_status'] == 'Inoperative', \
        f"Expected ChangeAvailabilityRequest.operationalStatus Inoperative, got {request['operational_status']}"
    evse = request['evse'] or {}
    assert evse.get('id') == CONFIGURED_EVSE_ID, \
        f"Expected ChangeAvailabilityRequest.evse.id {CONFIGURED_EVSE_ID}, got {request['evse']}"
    assert evse.get('connector_id') == CONFIGURED_CONNECTOR_ID, \
        f"Expected ChangeAvailabilityRequest.evse.connectorId {CONFIGURED_CONNECTOR_ID}, got {request['evse']}"

    # 3. The Test System notifies the CSMS about the current state of the connector: StatusNotificationRequest with
    #    connectorStatus Unavailable, evseId <Configured evseId>, connectorId <Configured connectorId>;
    #    NotifyEventRequest with trigger Delta, actualValue "Unavailable", component.name "Connector", component.evse.id
    #    <Configured evseId>, component.evse.connectorId <Configured connectorId>, variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.unavailable, evse_id=CONFIGURED_EVSE_ID,
                                   connector_id=CONFIGURED_CONNECTOR_ID)

    await cp.stop_when_quiet(start_task)
