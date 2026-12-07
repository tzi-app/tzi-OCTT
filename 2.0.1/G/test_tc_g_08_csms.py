"""
Test case name      Change Availability Connector - Inoperative to operative
Test case Id        TC_G_08_CSMS
Use case Id(s)      G03
Requirement(s)      N/a
System under test   CSMS

Description         This test case covers how the CSMS requests the Charging Station to change the availability of one
                    of the Connectors from one EVSE from Inoperative to Operative. A Connector is considered Operative
                    in any status other than Faulted and Unavailable.
Purpose             To verify if the CSMS is able to perform the change availability mechanism as described at the OCPP
                    specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          Unavailable for <Configured connectorId>
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to change the availability of a Connector to Operative.
1. The CSMS sends a ChangeAvailabilityRequest
2. The Test System responds with a ChangeAvailabilityResponse
   with status Accepted
3. The Test System notifies the CSMS about the current state of the connector.
   Message: StatusNotificationRequest
   - connectorStatus Available
   - evseId <Configured evseId>
   - connectorId <Configured connectorId>
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - component.evse.id <Configured evseId>
   - component.evse.connectorid <Configured connectorId>
   - variable.name "AvailabilityState"
4. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ChangeAvailabilityRequest
    - operationalStatus Operative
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
                               asks for (trigger API: call/ChangeAvailability, Operative), which step 1 checks
                               (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: its evse.connectorId, which step 1 checks. The Memory State is
                               the station's: before step 1 it reports this connector Unavailable
                               (StatusNotificationRequest and NotifyEventRequest), so that the CSMS knows it. Step 3
                               reports it Available (default 1)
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
async def test_tc_g_08(connection):
    """Change Availability Connector - Inoperative to operative."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: Memory State: Unavailable for <Configured connectorId>
    await cp.send_connector_status(ConnectorStatusEnumType.unavailable, evse_id=CONFIGURED_EVSE_ID,
                                   connector_id=CONFIGURED_CONNECTOR_ID)

    # Manual Action: Request the CSMS to change the availability of a Connector to Operative.
    # 1. The CSMS sends a ChangeAvailabilityRequest
    # 2. The Test System responds with a ChangeAvailabilityResponse with status Accepted
    cp._change_availability_response_status = ChangeAvailabilityStatusEnumType.accepted
    await cp.wait_for_request(cp._received_change_availability, send_call(BASIC_AUTH_CP, "ChangeAvailability", {
        "operationalStatus": "Operative", "evse": {"id": CONFIGURED_EVSE_ID, "connectorId": CONFIGURED_CONNECTOR_ID}}))

    # Tool validations step 1: operationalStatus Operative, evse.id <Configured evseId>, evse.connectorId <Configured
    # connectorId>
    request = cp._change_availability_data
    assert request['operational_status'] == 'Operative', \
        f"Expected ChangeAvailabilityRequest.operationalStatus Operative, got {request['operational_status']}"
    evse = request['evse'] or {}
    assert evse.get('id') == CONFIGURED_EVSE_ID, \
        f"Expected ChangeAvailabilityRequest.evse.id {CONFIGURED_EVSE_ID}, got {request['evse']}"
    assert evse.get('connector_id') == CONFIGURED_CONNECTOR_ID, \
        f"Expected ChangeAvailabilityRequest.evse.connectorId {CONFIGURED_CONNECTOR_ID}, got {request['evse']}"

    # 3. The Test System notifies the CSMS about the current state of the connector: StatusNotificationRequest with
    #    connectorStatus Available, evseId <Configured evseId>, connectorId <Configured connectorId>;
    #    NotifyEventRequest with trigger Delta, actualValue "Available", component.name "Connector", component.evse.id
    #    <Configured evseId>, component.evse.connectorId <Configured connectorId>, variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.available, evse_id=CONFIGURED_EVSE_ID,
                                   connector_id=CONFIGURED_CONNECTOR_ID)

    await cp.stop_when_quiet(start_task)
