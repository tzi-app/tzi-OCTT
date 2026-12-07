"""
Test case name      Cold Boot Charging Station - Pending/Rejected - SecurityError
Test case Id        TC_B_30_CSMS
Use case Id(s)      B02/B03
Requirement(s)      B02.FR.09, B03.FR.07
System under test   CSMS

Requirement Details:
    B02.FR.09: The CSMS SHALL respond with RPC Framework: CALLERROR: SecurityError.
        Precondition: The Charging Station has received a BootNotificationResponse with status Pending AND the Charging Station sends a RPC Framework: CALL message that is NOT a BootNotificationRequest or a message triggered by one of the following messages: TriggerMessageRequest, GetBaseReportRequest, GetReportRequest.
    B03.FR.07: CSMS SHALL respond with RPC Framework: CALLERROR: SecurityError.
        Precondition: B03.FR.03 AND Charging Station sends a message that is not a BootNotificationRequest

Description         The booting mechanism allows a Charging Station to provide some general information about the
                    Charging Station to the CSMS on startup AND it allows the Charging Station to request whether it
                    is allowed to start sending other OCPP messages. The CSMS may respond to the
                    BootNotificationRequest with status Pending or Rejected. During this state, the Charging Station is
                    not allowed to send RPC Framework: CALL message that is NOT a BootNotificationRequest or in case of
                    status Pending, a message triggered by one of the following messages: TriggerMessageRequest,
                    GetBaseReportRequest, GetReportRequest.
Purpose             To verify whether the CSMS is able to handle unauthorized messages from the Charging Station by
                    responding with a SecurityError.
Prerequisite(s)     The CSMS is configured to first respond to a BootNotificationRequest with status Pending or
                    Rejected.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a BootNotificationRequest
   with reason PowerUp
   chargingStation.model <Configured model>
   chargingStation.vendorName <Configured vendorName>
2. The CSMS responds with a BootNotificationResponse
3. The Test System notifies the CSMS about the current state of all connectors.
   Message: StatusNotificationRequest
       with connectorStatus Available
   Message: NotifyEventRequest
       with trigger Delta
       actualValue "Available"
       component.name "Connector"
       variable.name "AvailabilityState"
4. The CSMS responds with RPC Framework: CALLERROR: SecurityError.

Tool validations
* Step 2:
    Message: BootNotificationResponse
    - status Pending OR Rejected

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the CSMS for security profile 1, the station's profile
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - the station's identity. The Prerequisite is set with the trigger API: set-pending-boot
                                  (true) before step 1, and set-pending-boot (false) at the end of the test, so that
                                  the CSMS answers the next tests' boots Accepted (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 3 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import logging
import os

import pytest
from ocpp.exceptions import OCPPError
from ocpp.v201.enums import ConnectorStatusEnumType, RegistrationStatusEnumType

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from trigger import set_pending_boot
from utils import get_basic_auth_headers, validate_schema

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


async def expect_security_error(request, message):
    """Step 4: the CSMS responds to the request with RPC Framework: CALLERROR: SecurityError (B02.FR.09,
    B03.FR.07)."""
    with pytest.raises(OCPPError) as error:
        await request
    assert error.value.code == 'SecurityError', \
        f"Expected CALLERROR SecurityError for the {message}, got CALLERROR {error.value.code}: {error.value}"
    logging.info(f"CALLERROR SecurityError for the {message}")


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_30(connection, boots_accepted_after_test):
    """Cold Boot Charging Station - Pending/Rejected - SecurityError: the CSMS refuses the messages of a station it
    has not accepted."""
    assert connection.open

    # Prerequisite: the CSMS is configured to first respond to a BootNotificationRequest with status Pending
    await set_pending_boot(BASIC_AUTH_CP)

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends a BootNotificationRequest with reason PowerUp, chargingStation.model <Configured model>
    #    and chargingStation.vendorName <Configured vendorName>
    # 2. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification()
    assert boot_response is not None
    assert validate_schema(data=boot_response, schema_file_name='BootNotificationResponse.json')
    # Tool validations step 2: status Pending OR Rejected
    assert boot_response.status in (RegistrationStatusEnumType.pending, RegistrationStatusEnumType.rejected), \
        f"Expected BootNotificationResponse.status Pending or Rejected, got {boot_response.status}"

    # 3. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest with
    #    connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue "Available", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 4. The CSMS responds with RPC Framework: CALLERROR: SecurityError: to each of these requests, none of which is
    #    a BootNotificationRequest or triggered by the CSMS
    for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1):
        await expect_security_error(
            cp.send_status_notification(CONFIGURED_CONNECTOR_ID, ConnectorStatusEnumType.available, evse_id=evse_id),
            f"StatusNotificationRequest of EVSE {evse_id}")
        await expect_security_error(
            cp.send_notify_event([cp.availability_event(ConnectorStatusEnumType.available, evse_id,
                                                        CONFIGURED_CONNECTOR_ID)]),
            f"NotifyEventRequest of EVSE {evse_id}")

    await cp.stop_when_quiet(start_task)
