"""
Test case name      Cold Boot Charging Station - Pending
Test case Id        TC_B_02_CSMS
Use case Id(s)      B02
Requirement(s)      B02.FR.01, B02.FR.06
System under test   CSMS

Requirement Details:
    B02.FR.01: The CSMS MAY send messages to retrieve information from the Charging Station (as described in use cases B06, B07, B08) or change its configuration by SetVariablesRequest (as described in use case B05). The Charging Station SHALL respond to these messages.
        Precondition: After the Charging Station received the Pending status.
    B02.FR.06: The communication channel SHALL NOT be closed by either the Charging Station or the CSMS.
        Precondition: When the CSMS returns the Pending status

Description         The booting mechanism allows a Charging Station to provide some general information about the
                    Charging Station to the CSMS on startup AND it allows the Charging Station to request whether it
                    is allowed to start sending other OCPP messages. The CSMS may respond to the
                    BootNotificationRequest with status Pending. The Pending status can indicate that the CSMS wants
                    to retrieve or set certain information on the Charging Station before it will accept the Charging
                    Station.
Purpose             To verify whether the CSMS is able to accept the communications of a registered Charging Station.
Prerequisite(s)     The CSMS is configured to first respond to a BootNotificationRequest with status Pending.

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
Note(s):
- If the interval in the BootNotificationResponse equals 0, the Test System will wait <Configured heartbeatInterval>
  seconds, before sending another BootNotificationRequest.
- If the interval in the BootNotificationResponse > 0, the Test System will wait <Interval provided at the
  BootNotificationResponse> seconds, before sending another BootNotificationRequest.
- During this interval, the CSMS may send messages to retrieve information from the Charging Station (as described in
  use cases B06, B07, B08) or change its configuration by SetVariablesRequest (as described in use case B05). The Test
  System will respond to these messages.
3. The Test System sends a BootNotificationRequest
   with reason PowerUp
   chargingStation.model <Configured model>
   chargingStation.vendorName <Configured vendorName>
4. The CSMS responds with a BootNotificationResponse
5. The Test System notifies the CSMS about the current state of all connectors.
   Message: StatusNotificationRequest
       with connectorStatus Available
   Message: NotifyEventRequest
       with trigger Delta
       actualValue "Available"
       component.name "Connector"
       variable.name "AvailabilityState"
6. The CSMS responds accordingly.

Tool validations
* Step 2:
    Message: BootNotificationResponse
    - status Pending
* Step 3:
    Message: BootNotificationResponse
    - status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the station verifies the CSMS's server certificate with, at
                                     a wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity. The Prerequisite is set with the trigger API:
                                     set-pending-boot (true before step 1, false after step 2) (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_HEARTBEAT_INTERVAL  - <Configured heartbeatInterval>: the wait before step 3, in seconds, when the
                                     interval of step 2 is 0 (default 10)
    CONFIGURED_NUMBER_OF_EVSES     - the EVSEs whose connector step 5 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID        - the connector of each EVSE (default 1)
"""

import asyncio
import os
import time

import pytest
from ocpp.v201.enums import ConnectorStatusEnumType, RegistrationStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import set_pending_boot
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url, validate_schema

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONFIGURED_HEARTBEAT_INTERVAL = int(os.environ['CONFIGURED_HEARTBEAT_INTERVAL'])


@pytest.mark.asyncio
async def test_tc_b_02(boots_accepted_after_test):
    """Cold Boot Charging Station - Pending: the CSMS first responds Pending, then Accepted."""
    # Prerequisite: the CSMS is configured to first respond to a BootNotificationRequest with status Pending
    await set_pending_boot(BASIC_AUTH_CP)

    uri = station_url(BASIC_AUTH_CP)
    headers = get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)
    assert ws.open

    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends a BootNotificationRequest with reason PowerUp, chargingStation.model <Configured model>
    #    and chargingStation.vendorName <Configured vendorName>
    # 2. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification()
    assert boot_response is not None
    assert validate_schema(data=boot_response, schema_file_name='BootNotificationResponse.json')
    # Tool validation step 2: status Pending
    assert boot_response.status == RegistrationStatusEnumType.pending, \
        f"Expected BootNotificationResponse.status Pending, got {boot_response.status}"
    # The CSMS was configured to respond Pending first: it accepts the next BootNotificationRequest
    await set_pending_boot(BASIC_AUTH_CP, pending=False)

    # Note(s): if the interval in the BootNotificationResponse equals 0, the Test System waits <Configured
    # heartbeatInterval> seconds, otherwise the interval, before sending another BootNotificationRequest. During this
    # interval the CSMS may send messages (B05, B06, B07, B08): the station responds to them.
    interval = boot_response.interval if boot_response.interval > 0 else CONFIGURED_HEARTBEAT_INTERVAL
    await asyncio.sleep(interval)
    # B02.FR.06: when the CSMS returns the Pending status, the communication channel SHALL NOT be closed
    assert ws.open, "The CSMS closed the connection after it responded Pending (B02.FR.06)"

    # 3. The Test System sends a BootNotificationRequest with reason PowerUp, chargingStation.model <Configured model>
    #    and chargingStation.vendorName <Configured vendorName>
    # 4. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification()
    assert boot_response is not None
    assert validate_schema(data=boot_response, schema_file_name='BootNotificationResponse.json')
    # Tool validation "Step 3" (the BootNotificationResponse of step 4): status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 5. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest with
    #    connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue "Available", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 6. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
