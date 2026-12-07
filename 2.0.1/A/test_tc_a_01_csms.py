"""
Test case name      Basic Authentication - Valid username/password combination
Test case Id        TC_A_01_CSMS
Use case Id(s)      A00, B01
Requirement(s)      A00.FR.204, B01.FR.02
System under test   CSMS

Requirement Details:
    A00.FR.204: The username SHALL be equal to the Charging Station identity, which is the identifying string of the Charging Station as it uses it in the OCPP-J connection URL. When using Basic Authentication, the Charging Station identity may not contain the character ":". Otherwise the CSMS may be unable to separate the username from the password.
        Precondition: A00.FR.203
    B01.FR.02: The CSMS SHALL respond to indicate whether it will accept the Charging Station.
        Precondition: B01.FR.01 The CSMS has received BootNotificationRequest from the Charging Station.

Description         The Charging Station uses Basic authentication to authenticate itself to the CSMS, when using
                    security profile 1 or 2.
Purpose             To verify whether the CSMS is able to validate the (valid) Basic authentication credentials provided
                    by the Charging Station at the connection request.
Prerequisite(s)     The CSMS supports security profile 1 and/or 2

Before (Preparations)
Configuration State:   The CSMS must have a password configured that equals the configured BasicAuthPassword at the Test
                       System.
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a HTTP upgrade request with an Authorization header, containing a username/password
   combination.
2. The CSMS validates the username/password combination AND upgrades the connection to a (secured) WebSocket
   connection.
Note(s):
- The Authorization header is formatted as follows:
  AUTHORIZATION: Basic <Base64 encoded(<Configured ChargingStationId>:<Configured BasicAuthPassword>)>
3. The Test System sends a BootNotificationRequest
4. The CSMS responds with a BootNotificationResponse
5. The Test System notifies the CSMS about the current state of all connectors.
6. The CSMS responds accordingly.

Tool validations
* Step 4:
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
    CP201_SP1                   - <Configured ChargingStationId>: the station's identity, and the username of step 1
                                  (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - <Configured BasicAuthPassword>: the password of step 1, which the CSMS has as well
                                  (Configuration State) (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 5 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import os

import pytest
from ocpp.v201.enums import ConnectorStatusEnumType, RegistrationStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, validate_schema

BASIC_AUTH_CP = os.environ['CP201_SP1']
TEST_USER_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, TEST_USER_PASSWORD))],
                         indirect=True)
async def test_tc_a_01(connection):
    # 1. The Test System sends a HTTP upgrade request with an Authorization header: Basic
    #    <Base64 encoded(<Configured ChargingStationId>:<Configured BasicAuthPassword>)>
    # 2. The CSMS validates the username/password combination AND upgrades the connection
    assert connection.open, f"The CSMS refused the connection upgrade: HTTP {connection.status_code}"
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 3. The Test System sends a BootNotificationRequest
    # 4. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification()
    assert validate_schema(data=boot_response, schema_file_name='BootNotificationResponse.json')
    # Tool validation step 4: status must be Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 5. The Test System notifies the CSMS about the current state of all connectors: Available, with a
    #    StatusNotificationRequest and a NotifyEventRequest (AvailabilityState) for each, as in the Booted state
    # 6. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
