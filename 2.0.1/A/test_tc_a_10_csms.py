"""
Test case name      Update Charging Station Password for HTTP Basic Authentication - Rejected
Test case Id        TC_A_10_CSMS
Use case Id(s)      A01
Requirement(s)      A01.FR.02, A01.FR.04, A01.FR.05
System under test   CSMS

Requirement Details:
    A01.FR.02: To set a Charging Station’s basic authorization password via OCPP, the CSMS SHALL send the Charging Station a SetVariablesRequest message with the BasicAuthPassword Configuration Variable.
    A01.FR.04: The CSMS SHALL assume that the Charging Station has NOT changed the password. Therefore the CSMS SHALL keep accepting the old credentials.
        Precondition: A01.FR.02 AND The Charging Station responds to this SetVariablesRequest with a SetVariablesResponse with status other than Accepted
    A01.FR.05: While the CSMS SHALL still accepts a connection from the Charging Station, it MAY restrict the functionality that the Charging Station can use. The CSMS can use the BootNotification state: Pending for this. During the Pending state, the CSMS can for example retry to update the credentials.
        Precondition: A01.FR.04

Description         This test case defines how to use the BasicAuthPassword, the password used to authenticate Charging
                    Stations in security profile 1 (Basic Authentication) and security profile 2 (TLS with Basic
                    Authentication)
Purpose             To verify if the CSMS keeps accepting the old credentials and keeps communication when the new
                    BasicAuthPassword is rejected as described at the OCPP specification.
Prerequisite(s)     The CSMS supports security profile 1 and/or 2

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        N/a

Main (Test scenario)
1. The CSMS sends a SetVariablesRequest with:
   setVariableData[1]:
   - variable.name = "BasicAuthPassword"
   - component.name = "SecurityCtrlr"
   - attributeValue = "<NewPassword>"
2. The Test System responds with a SetVariablesResponse with status Rejected
3. The Test System sends a HTTP upgrade request with an Authorization header, containing a username/password
   combination (with the old BasicAuthPassword).
Note(s):
- The Authorization header is formatted as follows:
  AUTHORIZATION: Basic <Base64 encoded(<Configured ChargingStationId>:<OLD Configured BasicAuthPassword>)>
4. The CSMS validates the username/password combination AND upgrades the connection to a (secured) WebSocket
   connection.
5. The Test System sends a BootNotificationRequest
6. The CSMS responds with a BootNotificationResponse
7. The Test System notifies the CSMS about the current state of all connectors.
8. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message: SetVariableRequest
    - variable.name = "BasicAuthPassword"
    - component.name = "SecurityCtrlr"
* Step 6:
    Message: BootNotificationResponse
    - status must be Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the CSMS for security profile 1, the station's profile
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - <Configured ChargingStationId>: the station's identity, and the username of step 3
                                  (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - <OLD Configured BasicAuthPassword>: the station's Basic Auth password, before step 1
                                  and in step 3. The test sets it again in the CSMS at its end (trigger API
                                  set-basic-auth-password), for the tests that follow (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 7 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import os
import time
import logging

import pytest

from ocpp.v201.enums import (
    RegistrationStatusEnumType, ConnectorStatusEnumType, SetVariableStatusEnumType
)

from tzi_charge_point import TziChargePoint
from trigger import trigger_v201, set_basic_auth_password
from utils import get_basic_auth_headers, create_ssl_context, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


def basic_auth_password_entry(cp):
    """The setVariableData entry for BasicAuthPassword of the last SetVariablesRequest that the station received, or
    None. The CSMS may send other SetVariablesRequests first (TariffFallbackMessage, for example)."""
    return next((var for var in cp._set_variables_data or []
                 if var.get('variable', {}).get('name') == 'BasicAuthPassword'), None)


@pytest.mark.asyncio
async def test_tc_a_10():
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    ssl_ctx = create_ssl_context(ca_cert=TLS_CA_CERT) if uri.startswith('wss://') else None

    # The station is connected with its configured password
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD),
        ssl=ssl_ctx,
    )

    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    # Step 2: the Test System rejects the new password
    cp._set_variables_response_status = SetVariableStatusEnumType.rejected
    start_task = asyncio.create_task(cp.start())

    try:
        # 1. The CSMS sends a SetVariablesRequest with BasicAuthPassword: the trigger API asks the CSMS to update the
        #    station's password. The station answers other SetVariablesRequests that come first too, and goes on
        #    waiting. The CSMS has the station's answer before the station reconnects; the trigger API call may fail
        #    after the request has arrived, since the station rejected the change (only logged).
        # 2. The Test System responds with a SetVariablesResponse with status Rejected
        await cp.wait_for_request(cp._received_set_variables, trigger_v201(cp_id, 'update-basic-auth-password'),
                                  until=lambda: basic_auth_password_entry(cp) is not None)
        set_var = basic_auth_password_entry(cp)

        # Tool validations step 1: variable.name "BasicAuthPassword", component.name "SecurityCtrlr"
        assert set_var.get('component', {}).get('name') == 'SecurityCtrlr', \
            f"Expected SecurityCtrlr component, got: {set_var}"

        logging.info("Rejected password change from CSMS")

        await cp.stop_when_quiet(start_task)
        await ws.close()

        # 3. The Test System sends a HTTP upgrade request with an Authorization header: Basic
        #    <Base64 encoded(<Configured ChargingStationId>:<OLD Configured BasicAuthPassword>)>
        # 4. The CSMS validates the username/password combination AND upgrades the connection
        ws = await connect_station(
            uri=uri,
            subprotocols=['ocpp2.0.1'],
            extra_headers=get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD),
            ssl=ssl_ctx,
        )

        time.sleep(0.5)

        cp = TziChargePoint(cp_id, ws)
        start_task = asyncio.create_task(cp.start())

        # 5. The Test System sends a BootNotificationRequest
        # 6. The CSMS responds with a BootNotificationResponse
        boot_response = await cp.send_boot_notification()
        # Tool validation step 6: status must be Accepted
        assert boot_response.status == RegistrationStatusEnumType.accepted, \
            f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

        # 7. The Test System notifies the CSMS about the current state of all connectors: Available, with a
        #    StatusNotificationRequest and a NotifyEventRequest (AvailabilityState) for each, as in the Booted state
        # 8. The CSMS responds accordingly.
        await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

        await cp.stop_when_quiet(start_task)
        await ws.close()
    finally:
        # The configured password again, should the CSMS have changed it after all, for the tests that follow
        await set_basic_auth_password(cp_id, BASIC_AUTH_CP_PASSWORD)
