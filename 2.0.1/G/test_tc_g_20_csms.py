"""
Test case name      Connector status Notification - Lock Failure
Test case Id        TC_G_20_CSMS
Use case Id(s)      G05
Requirement(s)      G05.FR.03
System under test   CSMS

Requirement Details:
    G05.FR.03: The CSMS SHALL respond with a NotifyEventResponse.
        Precondition: G05.FR.02

Description         This test case describes how the EV Driver is prevented from starting a charge session at the
                    Charging Station while the Connector is not locked properly.
Purpose             To verify if the CSMS responds on a notifyeventrequest as described at the OCPP specification.
Prerequisite(s)     - N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        N/a

Main (Test scenario)
1. The Test System sends a NotifyEventRequest with
   - eventData.trigger Delta
   - eventData.component.name "ConnectorPlugRetentionLock"
   - eventData.variable.name "Problem"
   - eventData.actualValue "true"
2. The CSMS responds with a NotifyEventResponse

Tool validations
N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID       - the EVSE of the connector whose lock fails (default 1)
    CONFIGURED_CONNECTOR_ID  - that connector: the event is raised by the station itself (eventNotificationType
                               HardWiredNotification), for the ConnectorPlugRetentionLock of this connector
                               (component.evse: the lock is located at the connector) (default 1)
"""

import asyncio
import logging
import os

import pytest

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import get_basic_auth_headers, now_iso

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_g_20(connection):
    """Connector status Notification - Lock Failure."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends a NotifyEventRequest with eventData.trigger Delta, eventData.component.name
    #    "ConnectorPlugRetentionLock", eventData.variable.name "Problem", eventData.actualValue "true"
    #    (G05.FR.02: the lock of the connector failed)
    # 2. The CSMS responds with a NotifyEventResponse (G05.FR.03)
    response = await cp.send_notify_event([{
        'event_id': cp.next_event_id(),
        'timestamp': now_iso(),
        'trigger': 'Delta',
        'actual_value': 'true',
        'event_notification_type': 'HardWiredNotification',
        'component': {'name': 'ConnectorPlugRetentionLock',
                      'evse': {'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID}},
        'variable': {'name': 'Problem'},
    }])
    assert response is not None, "No NotifyEventResponse"

    await cp.stop_when_quiet(start_task)
