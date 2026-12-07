"""
Test case name      Cold Boot Charging Station - Pending/Rejected - TriggerMessage
Test case Id        TC_B_31_CSMS
Use case Id(s)      B02, F06
Requirement(s)      N/a
System under test   CSMS

Description         The booting mechanism allows a Charging Station to provide some general information about the
                    Charging Station to the CSMS on startup AND it allows the Charging Station to request whether it
                    is allowed to start sending other OCPP messages.
Purpose             To verify whether the CSMS is able to send a TriggerMessageRequest to trigger a
                    BootNotificationRequest, before the interval expired.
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
3. The CSMS sends a TriggerMessageRequest
4. The Test System responds with a TriggerMessageResponse
   with status Accepted
5. The Test System sends a BootNotificationRequest
   with reason Triggered
   chargingStation.model <Configured model>
   chargingStation.vendorName <Configured vendorName>
6. The CSMS responds with a BootNotificationResponse
7. The Test System notifies the CSMS about the current state of all connectors.
   Message: StatusNotificationRequest
       with connectorStatus Available
   Message: NotifyEventRequest
       with trigger Delta
       actualValue "Available"
       component.name "Connector"
       variable.name "AvailabilityState"
8. The CSMS responds accordingly.

Tool validations
* Step 2:
    Message: BootNotificationResponse
    - status Pending OR Rejected
* Step 3:
    Message: TriggerMessageRequest
    - requestedMessage BootNotification
* Step 6:
    Message: BootNotificationResponse
    - status Accepted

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
                                  (true before step 1, false after step 2). The trigger API (call/TriggerMessage) makes
                                  the CSMS send the TriggerMessageRequest of step 3 (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 7 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.enums import ConnectorStatusEnumType, RegistrationStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call, set_pending_boot
from utils import get_basic_auth_headers, validate_schema

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_31(connection, boots_accepted_after_test):
    """Cold Boot Charging Station - Pending/Rejected - TriggerMessage: the CSMS triggers a BootNotificationRequest."""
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
    # The CSMS was configured to respond Pending first: it accepts the next BootNotificationRequest
    await set_pending_boot(BASIC_AUTH_CP, pending=False)

    # 3. The CSMS sends a TriggerMessageRequest
    # 4. The Test System responds with a TriggerMessageResponse with status Accepted
    await cp.wait_for_request(cp._received_trigger_message,
                              send_call(BASIC_AUTH_CP, "TriggerMessage", {"requestedMessage": "BootNotification"}))
    # Tool validations step 3: requestedMessage BootNotification
    assert cp._trigger_message_data == 'BootNotification', \
        f"Expected TriggerMessageRequest.requestedMessage BootNotification, got {cp._trigger_message_data}"

    # 5. The Test System sends a BootNotificationRequest with reason Triggered, chargingStation.model <Configured
    #    model> and chargingStation.vendorName <Configured vendorName>
    # 6. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason='Triggered')
    assert boot_response is not None
    assert validate_schema(data=boot_response, schema_file_name='BootNotificationResponse.json')
    # Tool validations step 6: status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 7. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest with
    #    connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue "Available", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 8. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
