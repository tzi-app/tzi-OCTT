"""
Test case name      Set Variable Monitoring - Periodic event
Test case Id        TC_N_24_CSMS
Use case Id(s)      N08
Requirement(s)      N08.FR.02
System under test   CSMS

Requirement Details:
    N08.FR.02: The CSMS SHALL respond with an empty NotifyEventResponse.
        Precondition: When the CSMS receives an NotifyEventRequest

Description         Charging Station sends a periodic NotifyEventRequest.
Purpose             To test that CSMS returns a NotifyEventResponse.
                    Note: this is identical to TC_N_21_CSMS, only with a periodic event.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Tester makes Test System send a NotifyEventRequest message.
1. Test System sends NotifyEventRequest message.
2. CSMS returns NotifyEventResponse message.
Note(s):
- Step 1 and 2 will be repeated n times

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
    CONFIGURED_EVSE_ID      - the EVSE whose AvailabilityState the events of step 1 report (default 1)
    Steps 1 and 2 are repeated 3 times (PERIODIC_EVENTS). Each event is one of a hard-wired Periodic monitor
    (PERIODIC_MONITOR_ID = 1) on the AvailabilityState of the EVSE, as in TC_N_21: trigger Periodic (N08.FR.05), the
    variable's value Available, and the variableMonitoringId of the monitor (N07.FR.06). Each NotifyEventRequest is the
    only part of its report, with seqNo 0 (N08.FR.04).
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

# n, the number of periodic events
PERIODIC_EVENTS = 3
# The id of the station's hard-wired Periodic monitor on the AvailabilityState of the EVSE
PERIODIC_MONITOR_ID = 1


@pytest.mark.asyncio
async def test_tc_n_24():
    """Set Variable Monitoring - Periodic event."""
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

    for i in range(1, PERIODIC_EVENTS + 1):
        # 1. The station sends NotifyEventRequest: its periodic monitor reports the AvailabilityState of the EVSE
        response = await cp.send_notify_event([{
            'event_id': cp.next_event_id(),
            'timestamp': now_iso(),
            'trigger': EventTriggerEnumType.periodic,
            'actual_value': 'Available',
            'event_notification_type': EventNotificationEnumType.hard_wired_monitor,
            'component': {'name': 'EVSE', 'evse': {'id': EVSE_ID}},
            'variable': {'name': 'AvailabilityState'},
            'variable_monitoring_id': PERIODIC_MONITOR_ID,
        }])

        # Tool validation step 2: NotifyEventResponse with empty body
        assert response.custom_data is None, \
            f"Event {i}: expected a NotifyEventResponse with empty body, got {response}"
        logging.info(f"TC_N_24 event {i}: NotifyEventResponse received")

    logging.info("TC_N_24 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
