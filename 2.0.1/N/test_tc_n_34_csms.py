"""
TC_N_34 - Retrieve Log Information - Rejected
Use case: N01 | Requirements: N/a
System under test: CSMS

Description:
    The CSMS sends a GetLogRequest to the Charging Station. The Charging Station
    responds with GetLogResponse with status = Rejected.

Purpose:
    To verify if the CSMS correctly handles a Rejected response from the
    Charging Station when requesting log information.

Main:
    1. CSMS sends GetLogRequest
    2. OCTT responds GetLogResponse with status = Rejected

Tool validations:
    * N/a

Configuration:
    CSMS_ADDRESS              - WebSocket URL of the CSMS
    BASIC_AUTH_CP             - Charge Point identifier
    BASIC_AUTH_CP_PASSWORD    - Charge Point password
    CONFIGURED_CONNECTOR_ID   - Connector id (default 1)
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
    LogStatusEnumType,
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
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


@pytest.mark.asyncio
async def test_tc_n_34():
    """Retrieve Log Information - Rejected."""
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

    # Set response status to Rejected before starting
    cp._get_log_response_status = LogStatusEnumType.rejected

    start_task = asyncio.create_task(cp.start())

    # Boot and establish session
    boot_response = await cp.send_boot_notification()
    assert boot_response.status == RegistrationStatusEnumType.accepted

    await cp.send_status_notification(CONNECTOR_ID, ConnectorStatusEnumType.available)

    # Trigger CSMS to send GetLogRequest
    await send_call(cp_id, "GetLog", {
        "logType": "DiagnosticsLog",
        "requestId": 1,
        "log": {"remoteLocation": "https://example.com/logs"},
    })

    # Steps 1-2: Wait for CSMS to send GetLogRequest, OCTT responds Rejected
    await asyncio.wait_for(
        cp._received_get_log.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )

    assert cp._get_log_data is not None

    logging.info("TC_N_34 completed successfully")
    await cp.stop_when_quiet(start_task)
    await ws.close()
