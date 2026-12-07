"""
Test case name      Trigger message - StatusNotification - Specific EVSE - Occupied
Test case Id        TC_F_24_CSMS
Use case Id(s)      F06
Requirement(s)      F06.FR.01,F06.FR.02,F06.FR.13
System under test   CSMS

Requirement Details:
    F06.FR.01: In the TriggerMessageRequest message, the CSMS SHALL indicate which message(s) it wishes to receive.
    F06.FR.02: The CSMS MAY indicate to which EVSE this request applies.
        Precondition: F06.FR.01. For every such requested message.
    F06.FR.13: The CSMS SHALL set the connectorId field
        Precondition: When sending a TriggerMessageRequest with requestedMessage set to: StatusNotification

Description         The CSMS can request a Charging Station to send Charging Station-initiated messages. In the request
                    the CSMS indicates which message it wishes to receive.
Purpose             To verify if the CSMS is able to trigger the Charging Station to send a StatusNotificationRequest
                    for a specific occupied EVSE, using a TriggerMessageRequest.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System notifies the CSMS about the current state of the connector.
   Message: StatusNotificationRequest
   - connectorStatus Occupied
   - evseId <Configured evseId>
   - connectorId <Configured connectorId>
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Occupied"
   - component.name "Connector"
   - component.evse.id <Configured evseId>
   - component.evse.connectorid <Configured connectorId>
   - variable.name "AvailabilityState"
2. The CSMS responds accordingly.
3. The CSMS sends a TriggerMessageRequest
4. The Test System responds with a TriggerMessageResponse
   with status Accepted
5. The Test System notifies the CSMS about the current state of the connector.
   Message: StatusNotificationRequest
   - connectorStatus Occupied
   - evseId <Configured evseId>
   - connectorId <Configured connectorId>
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Occupied"
   - component.name "Connector"
   - component.evse.id <Configured evseId>
   - component.evse.connectorid <Configured connectorId>
   - variable.name "AvailabilityState"
6. The CSMS responds accordingly.

Tool validations
* Step 1:
Message: TriggerMessageRequest
- requestedMessage must be StatusNotification
- evse.id must be <Configured evseId>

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
    CONFIGURED_EVSE_ID       - <Configured evseId>: the evse.id of the TriggerMessageRequest of step 3 that the test
                               asks for (trigger API: call/TriggerMessage, requestedMessage StatusNotification), which
                               the tool validations check (they are labelled Step 1), and the EVSE that steps 1 and 5
                               report (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: its evse.connectorId, which the CSMS SHALL set for a
                               StatusNotification (F06.FR.13, a requirement of this test case) and the test checks along
                               with the tool validations, and the connector that steps 1 and 5 report (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import (
    ConnectorStatusEnumType,
    MessageTriggerEnumType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
async def test_tc_f_24():
    """Trigger message - StatusNotification - Specific EVSE - Occupied."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System notifies the CSMS about the current state of the connector:
    #    StatusNotificationRequest - connectorStatus Occupied, evseId <Configured evseId>, connectorId <Configured
    #    connectorId>; NotifyEventRequest - trigger Delta, actualValue "Occupied", component.name "Connector",
    #    component.evse.id <Configured evseId>, component.evse.connectorId <Configured connectorId>, variable.name
    #    "AvailabilityState"
    # 2. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.occupied, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # 3. The CSMS sends a TriggerMessageRequest
    # 4. The Test System responds with a TriggerMessageResponse with status Accepted (the default of TziChargePoint)
    await cp.wait_for_request(cp._received_trigger_message, send_call(BASIC_AUTH_CP, "TriggerMessage", {
        "requestedMessage": "StatusNotification",
        "evse": {"id": EVSE_ID, "connectorId": CONNECTOR_ID},
    }))

    # Tool validation (labelled Step 1 in the test case; the TriggerMessageRequest of step 3): requestedMessage must be
    # StatusNotification, evse.id must be <Configured evseId>
    assert cp._trigger_message_data == MessageTriggerEnumType.status_notification, \
        f"Expected requestedMessage=StatusNotification, got {cp._trigger_message_data}"
    evse = cp._trigger_message_evse
    assert evse is not None, "Expected evse to be present"
    assert evse.get('id') == EVSE_ID, f"Expected evse.id={EVSE_ID}, got {evse.get('id')}"
    # F06.FR.13: for a StatusNotification the CSMS SHALL set the connectorId: the connector the station reports on
    assert evse.get('connector_id') == CONNECTOR_ID, \
        f"Expected evse.connectorId={CONNECTOR_ID} (F06.FR.13), got {evse.get('connector_id')}"

    # 5. The Test System notifies the CSMS about the current state of the connector: the same StatusNotificationRequest
    #    and NotifyEventRequest as in step 1 (Occupied)
    # 6. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.occupied, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    await cp.stop_when_quiet(start_task)
    await ws.close()
