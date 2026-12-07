"""
Test case name      Alert Event - HardWiredMonitor
Test case Id        TC_N_21_CSMS
Use case Id(s)      N07
Requirement(s)      N07.FR.03
System under test   CSMS

Requirement Details:
    N07.FR.03: The CSMS SHALL respond with an empty NotifyEventResponse.
        Precondition: When the CSMS receives an NotifyEventRequest

Description         Charging Station sends an NotifyEventRequest for a HardWiredMonitor.
Purpose             To test that the CSMS is able to handle a HardWiredMonitor.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Test System sends NotifyEventRequest message with
   eventNotificationType = HardWiredMonitor
2. CSMS returns NotifyEventResponse message.

Tool validations
* Step 2:
Message: NotifyEventResponse with empty body.

Post scenario validations:
N/A

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID      - the EVSE whose AvailabilityState the event of step 1 reports (default 1)
    The event of step 1 is one of a hard-wired Delta monitor (HARD_WIRED_MONITOR_ID = 1) on the AvailabilityState of the
    EVSE: trigger Delta (N07.FR.19: the variable is an optionList), actualValue Available, and the component, variable
    and variableMonitoringId that caused the event (N07.FR.06). It is the first (only) NotifyEventRequest for the event,
    with seqNo 0 (N07.FR.07).
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import EventTriggerEnumType, EventNotificationEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso, build_default_ssl_context, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])

# The id of the station's hard-wired Delta monitor on the AvailabilityState of the EVSE
HARD_WIRED_MONITOR_ID = 1


@pytest.mark.asyncio
async def test_tc_n_21():
    """Alert Event - HardWiredMonitor."""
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

    # 1. The station sends NotifyEventRequest with eventNotificationType HardWiredMonitor: its hard-wired Delta monitor
    # on the AvailabilityState of the EVSE was triggered
    response = await cp.send_notify_event([{
        'event_id': cp.next_event_id(),
        'timestamp': now_iso(),
        'trigger': EventTriggerEnumType.delta,
        'actual_value': 'Available',
        'event_notification_type': EventNotificationEnumType.hard_wired_monitor,
        'component': {'name': 'EVSE', 'evse': {'id': EVSE_ID}},
        'variable': {'name': 'AvailabilityState'},
        'variable_monitoring_id': HARD_WIRED_MONITOR_ID,
    }])

    # Tool validation step 2: NotifyEventResponse with empty body
    assert response.custom_data is None, f"Expected a NotifyEventResponse with empty body, got {response}"

    logging.info("TC_N_21 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
