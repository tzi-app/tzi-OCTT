"""
Test case name      Reset Charging Station - Without ongoing transaction - OnIdle
Test case Id        TC_B_20_CSMS
Use case Id(s)      B11
Requirement(s)      B11.FR.04
System under test   CSMS

Requirement Details:
    B11.FR.04: The Charging Station SHALL proceed as described in use case B01 - Cold Boot Charging Station.
        Precondition: B11.FR.03

Description         This test case covers how the CSMS can request the Charging Station to reset itself by sending a
                    ResetRequest without any ongoing transaction. This could for example be necessary if the Charging
                    Station is not functioning correctly.
Purpose             To verify if the CSMS is able to perform the reset mechanism as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to reboot the Charging Station with type _OnIdle
1. The CSMS sends a ResetRequest
2. The Test System responds with a ResetResponse
   with status Accepted
3. The Test System sends a BootNotificationRequest
4. The CSMS responds with a BootNotificationResponse
5. The Test System notifies the CSMS about the current state of all connectors.
   Message: StatusNotificationRequest
   - connectorStatus Available
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - variable.name "AvailabilityState"
6. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ResetRequest
    - evseId must be omitted
* Step 4:
    Message BootNotificationResponse
    - status Accepted

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the CSMS for security profile 1, the station's profile
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - the station's identity. The station reboots by closing its connection and connecting
                                  again; its BootNotificationRequest has reason RemoteReset, the reason of the boot
                                  (B01.FR.09) (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 5 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import logging
import os
import time

import pytest
from ocpp.v201.enums import ConnectorStatusEnumType, RegistrationStatusEnumType, ResetStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import reset
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


async def connect(uri, headers, ssl_ctx):
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)
    return ws


@pytest.mark.asyncio
async def test_tc_b_20():
    """Reset Charging Station - Without ongoing transaction - OnIdle."""
    uri = station_url(BASIC_AUTH_CP)
    headers = get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect(uri, headers, ssl_ctx)

    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    cp._reset_response_status = ResetStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Request the CSMS to reboot the Charging Station with type OnIdle
    # 1. The CSMS sends a ResetRequest
    # 2. The Test System responds with a ResetResponse with status Accepted
    await cp.wait_for_request(cp._received_reset, reset(BASIC_AUTH_CP, "OnIdle"))
    reset_request = cp._reset_data
    assert reset_request['type'] == 'OnIdle', \
        f"Expected the ResetRequest of the Manual Action, type OnIdle, got {reset_request['type']}"
    # Tool validations step 1: evseId must be omitted
    assert reset_request['evse_id'] is None, f"Expected ResetRequest.evseId omitted, got {reset_request['evse_id']}"

    # The station reboots: it closes its connection and connects again
    await cp.stop_when_quiet(start_task)
    await ws.close()
    ws = await connect(uri, headers, ssl_ctx)
    cp = TziChargePoint(BASIC_AUTH_CP, ws)
    start_task = asyncio.create_task(cp.start())

    # 3. The Test System sends a BootNotificationRequest (reason RemoteReset: it reboots because of the ResetRequest)
    # 4. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason='RemoteReset')
    assert boot_response is not None
    # Tool validations step 4: status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 5. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest with
    #    connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue "Available", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 6. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
    await ws.close()
