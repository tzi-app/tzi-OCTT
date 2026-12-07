"""
Test case name      Alert Event - Variable monitoring on write only
Test case Id        TC_N_48_CSMS
Use case Id(s)      N07
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         NotifyEventRequest reports every Component/Variable for which a VariableMonitoring setting was
                    triggered. Only the VariableMonitoring settings that are responsible for triggering an event are
                    included.
Purpose             To verify if the CSMS is able to read a request from a trigger from a variablemonitor which is
                    write only as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        N/a

Main (Test scenario)
1. The Test System sends a NotifyEventRequest with
   eventData.actualValue empty
2. The CSMS responds with a NotifyEventResponse .

Tool validations
N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    The event of step 1 is one of a hard-wired Delta monitor (WRITE_ONLY_MONITOR_ID = 1) on a write-only variable,
    SecurityCtrlr.BasicAuthPassword (mutability WriteOnly, the one write-only variable of the OCPP 2.0.1 device model):
    trigger Delta (N07.FR.19: the variable is a string), actualValue empty (N07.FR.10), and the component, variable and
    variableMonitoringId that caused the event (N07.FR.06). It is the first (only) NotifyEventRequest for the event,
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

# The id of the station's hard-wired Delta monitor on SecurityCtrlr.BasicAuthPassword
WRITE_ONLY_MONITOR_ID = 1


@pytest.mark.asyncio
async def test_tc_n_48():
    """Alert Event - Variable monitoring on write only."""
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

    # 1. The station sends NotifyEventRequest with eventData.actualValue empty: its monitor on the write-only
    # BasicAuthPassword was triggered (N07.FR.10); 2. the CSMS responds with NotifyEventResponse
    await cp.send_notify_event([{
        'event_id': cp.next_event_id(),
        'timestamp': now_iso(),
        'trigger': EventTriggerEnumType.delta,
        'actual_value': '',
        'event_notification_type': EventNotificationEnumType.hard_wired_monitor,
        'component': {'name': 'SecurityCtrlr'},
        'variable': {'name': 'BasicAuthPassword'},
        'variable_monitoring_id': WRITE_ONLY_MONITOR_ID,
    }])

    logging.info("TC_N_48 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
