"""
TC_L_20 - Publish Firmware - PublishFailed
Use case: L03 | Requirements: N/a
System under test: CSMS

Description:
    This test case covers the publish firmware process where the Charging Station downloads and
    verifies the checksum, but fails to publish the firmware.

Purpose:
    To verify if the CSMS correctly handles a PublishFailed publish firmware status notification
    from the Charging Station.

Main:
    1. CSMS sends PublishFirmwareRequest
    2. CS responds with PublishFirmwareResponse (status=Accepted)
    3. CS sends PublishFirmwareStatusNotification progression:
       Downloading -> Downloaded -> ChecksumVerified -> PublishFailed

Tool validations:
    N/a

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
    PublishFirmwareStatusEnumType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station, finish_manual_action
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


@pytest.mark.asyncio
async def test_tc_l_20():
    """Publish Firmware - PublishFailed."""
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

    # Step 1-2: Trigger CSMS to send PublishFirmwareRequest
    async def trigger_publish_firmware():
        await asyncio.sleep(1)
        await send_call(cp_id, "PublishFirmware", {
            "location": "https://example.com/firmware-v2.0.bin",
            "checksum": "abc123def456",
            "requestId": 1,
        })
    trigger_task = asyncio.create_task(trigger_publish_firmware())
    await asyncio.wait_for(
        cp._received_publish_firmware.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )
    await finish_manual_action(trigger_task)

    assert cp._publish_firmware_data is not None
    request_id = cp._publish_firmware_data['request_id']

    # CS responded with Accepted (handled by on_publish_firmware handler)

    # PublishFirmwareStatusNotification - Downloading
    resp = await cp.send_publish_firmware_status_notification_request(
        status=PublishFirmwareStatusEnumType.downloading,
        request_id=request_id,
    )
    assert resp is not None

    # PublishFirmwareStatusNotification - Downloaded
    resp = await cp.send_publish_firmware_status_notification_request(
        status=PublishFirmwareStatusEnumType.downloaded,
        request_id=request_id,
    )
    assert resp is not None

    # PublishFirmwareStatusNotification - ChecksumVerified
    resp = await cp.send_publish_firmware_status_notification_request(
        status=PublishFirmwareStatusEnumType.checksum_verified,
        request_id=request_id,
    )
    assert resp is not None

    # PublishFirmwareStatusNotification - PublishFailed
    resp = await cp.send_publish_firmware_status_notification_request(
        status=PublishFirmwareStatusEnumType.publish_failed,
        request_id=request_id,
    )
    assert resp is not None

    logging.info("TC_L_20 completed successfully")
    await cp.stop_when_quiet(start_task)
    await ws.close()
