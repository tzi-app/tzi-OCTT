"""
TC_O_17 - Set Display Message - NotSupportedPriority
Use case: O01 | Requirements: N/a
System under test: CSMS

Description:
    This test case describes how the CSMS can be requested to sent an SetDisplayMessageRequest to the
    charging station. Depending on the given parameters the message shall be displayed a certain way
    and at a certain moment on the Charging Station.

Purpose:
    To verify if the CSMS is able to send a display message with a specific priority, on which the
    Charging station responds not supported, according to the DisplayMessage mechanism as described
    in the OCPP specification.

Main:
    1. The CSMS sends a SetDisplayMessageRequest
    2. The Test System responds with a SetDisplayMessageResponse with status NotSupportedPriority

Tool validations:
    * Step 1: Message SetDisplayMessageRequest
      - message.id <Generated Id>
      - message.priority <Configured priority>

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
    DisplayMessageStatusEnumType,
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
async def test_tc_o_17():
    """Set Display Message - NotSupportedPriority."""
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

    # Respond with NotSupportedPriority
    cp._set_display_message_response_status = DisplayMessageStatusEnumType.not_supported_priority

    # Trigger CSMS to send SetDisplayMessageRequest
    await send_call(cp_id, "SetDisplayMessage", {"message": {
        "id": 1, "priority": "AlwaysFront",
        "message": {"format": "UTF8", "content": "Priority test"},
    }})

    # Step 1-2: Wait for CSMS to send SetDisplayMessageRequest
    await asyncio.wait_for(
        cp._received_set_display_message.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )

    assert cp._set_display_message_data is not None
    message = cp._set_display_message_data['message']

    # Tool validation: message.id must be present
    msg_id = message.get('id')
    assert msg_id is not None, "message.id must be present in SetDisplayMessageRequest"

    # Tool validation: message.priority must be present
    msg_priority = message.get('priority')
    assert msg_priority is not None, "message.priority must be present in SetDisplayMessageRequest"

    # CS responded with NotSupportedPriority (handled by on_set_display_message handler)

    logging.info("TC_O_17 completed successfully")
    await cp.stop_when_quiet(start_task)
    await ws.close()
