"""
TC_N_09 - Set Variable Monitoring - Multiple elements on different component and variable
Use case: N04 | Requirements: N04.FR.01, N04.FR.02, N04.FR.17
N04.FR.01: When the Charging Station receives a SetVariableMonitoringRequest with an X number of SetMonitoringData elements The Charging Station SHALL respond with an SetVariableMonitoringResponse with an equal (X) number of SetMonitoringResult elements, one for every SetMonitoringData element in the SetVariableMonitoringRequest.
    Precondition: When the Charging Station receives a SetVariableMonitoringRequest with an X number of SetMonitoringData elements
N04.FR.02: Every SetMonitoringResult element in the SetVariableMonitoringResponse SHALL contain the same component and variable combination as one of the SetMonitoringData elements in the SetVariableMonitoringRequest.
    Precondition: N04.FR.01
N04.FR.17: When the CSMS sends a SetVariableMonitoringRequest with type Delta for a Variable that is NOT of a numeric type It is RECOMMENDED to use a value of 1. value is irrelevant for non-numeric types (e.g. any type except decimal or integer), since the monitor is triggered by
    Precondition: When the CSMS sends a SetVariableMonitoringRequest with type Delta for a Variable that is NOT of a numeric type
System under test: CSMS

Description:
    CSMS sends a request to activate monitors on different variables.

Purpose:
    To test that CSMS supports setting of multiple monitors on different variables.

Prerequisites:
    Monitors on:
    - Component "EVSE", evse <Configured evseId>, variable "AvailabilityState", monitor type Delta
    - Component "ChargingStation", variable "AvailabilityState", monitor type Delta

Main:
    1. CSMS sends SetVariableMonitoringRequest with:
       - setMonitoringData[0]: value=1, type=Delta, severity=8,
         component.name="EVSE", component.evse.id=<configured>, variable.name="AvailabilityState"
       - setMonitoringData[1]: value=1, type=Delta, severity=8,
         component.name="ChargingStation", variable.name="AvailabilityState"
    2. OCTT responds SetVariableMonitoringResponse with setMonitoringResult[0].status = Accepted

Tool validations:
    * Step 1: both setMonitoringData elements as described

Configuration:
    CSMS_ADDRESS              - WebSocket URL of the CSMS
    BASIC_AUTH_CP             - Charge Point identifier
    BASIC_AUTH_CP_PASSWORD    - Charge Point password
    CONFIGURED_CONNECTOR_ID   - Connector id (default 1)
    CONFIGURED_EVSE_ID        - EVSE id (default 1)
    CSMS_ACTION_TIMEOUT       - Seconds to wait for CSMS action (default 30)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import (
    RegistrationStatusEnumType,
    ConnectorStatusEnumType,
    MonitorEnumType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
CONFIGURED_EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


@pytest.mark.asyncio
async def test_tc_n_09():
    """Set Variable Monitoring - Multiple elements on different component and variable."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if CSMS_ADDRESS.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # Boot and establish session
    boot_response = await cp.send_boot_notification()
    assert boot_response.status == RegistrationStatusEnumType.accepted

    await cp.send_status_notification(CONNECTOR_ID, ConnectorStatusEnumType.available)

    # Trigger CSMS to send SetVariableMonitoringRequest
    await send_call(cp_id, "SetVariableMonitoring", {
        "setMonitoringData": [
            {
                "value": 1,
                "type": "Delta",
                "severity": 8,
                "component": {"name": "EVSE", "evse": {"id": CONFIGURED_EVSE_ID}},
                "variable": {"name": "AvailabilityState"},
            },
            {
                "value": 1,
                "type": "Delta",
                "severity": 8,
                "component": {"name": "ChargingStation"},
                "variable": {"name": "AvailabilityState"},
            },
        ],
    })

    # Step 1: Wait for CSMS to send SetVariableMonitoringRequest
    await asyncio.wait_for(
        cp._received_set_variable_monitoring.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )

    # Validate request content
    assert cp._set_variable_monitoring_data is not None
    assert len(cp._set_variable_monitoring_data) >= 2, \
        f"Expected at least 2 setMonitoringData elements, got {len(cp._set_variable_monitoring_data)}"

    # --- Validate setMonitoringData[0]: EVSE / AvailabilityState ---
    item0 = cp._set_variable_monitoring_data[0]

    assert item0.get('value') == 1, \
        f"Expected setMonitoringData[0].value=1, got {item0.get('value')}"

    assert item0.get('type') == MonitorEnumType.delta, \
        f"Expected setMonitoringData[0].type=Delta, got {item0.get('type')}"

    assert item0.get('severity') == 8, \
        f"Expected setMonitoringData[0].severity=8, got {item0.get('severity')}"

    component0 = item0.get('component', {})
    assert component0.get('name') == 'EVSE', \
        f"Expected setMonitoringData[0].component.name='EVSE', got {component0.get('name')}"

    evse0 = component0.get('evse', {})
    assert evse0.get('id') == CONFIGURED_EVSE_ID, \
        f"Expected setMonitoringData[0].component.evse.id={CONFIGURED_EVSE_ID}, got {evse0.get('id')}"

    variable0 = item0.get('variable', {})
    assert variable0.get('name') == 'AvailabilityState', \
        f"Expected setMonitoringData[0].variable.name='AvailabilityState', got {variable0.get('name')}"

    # --- Validate setMonitoringData[1]: ChargingStation / AvailabilityState ---
    item1 = cp._set_variable_monitoring_data[1]

    assert item1.get('value') == 1, \
        f"Expected setMonitoringData[1].value=1, got {item1.get('value')}"

    assert item1.get('type') == MonitorEnumType.delta, \
        f"Expected setMonitoringData[1].type=Delta, got {item1.get('type')}"

    assert item1.get('severity') == 8, \
        f"Expected setMonitoringData[1].severity=8, got {item1.get('severity')}"

    component1 = item1.get('component', {})
    assert component1.get('name') == 'ChargingStation', \
        f"Expected setMonitoringData[1].component.name='ChargingStation', got {component1.get('name')}"

    variable1 = item1.get('variable', {})
    assert variable1.get('name') == 'AvailabilityState', \
        f"Expected setMonitoringData[1].variable.name='AvailabilityState', got {variable1.get('name')}"

    logging.info("TC_N_09 completed successfully")
    await cp.stop_when_quiet(start_task)
    await ws.close()
