"""
Test case name      Trigger message - NotImplemented
Test case Id        TC_F_27_CSMS
Use case Id(s)      F06
Requirement(s)      F06.FR.08
System under test   CSMS

Requirement Details:
    F06.FR.08: The Charging Station SHALL respond with TriggerMessageResponse with status NotImplemented.
        Precondition: When the Charging Station receives a TriggerMessageRequest with a requestedMessage that it has not implemented

Description         The CSMS can request a Charging Station to send Charging Station-initiated messages. In the request
                    the CSMS indicates which message it wishes to receive.
Purpose             To verify if the CSMS is able to handle a Charging Station that does not support the requested
                    message value from a TriggerMessageRequest.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a TriggerMessageRequest
2. The Test System responds with a TriggerMessageResponse
   with status NotImplemented

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                              (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import TriggerMessageStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_f_27():
    """Trigger message - NotImplemented."""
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
    # The station has not implemented the requested message: it answers NotImplemented (F06.FR.08)
    cp._trigger_message_response_status = TriggerMessageStatusEnumType.not_implemented
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a TriggerMessageRequest
    # 2. The Test System responds with a TriggerMessageResponse with status NotImplemented
    await cp.wait_for_request(cp._received_trigger_message, send_call(BASIC_AUTH_CP, "TriggerMessage", {
        "requestedMessage": "PublishFirmwareStatusNotification",
    }))
    assert cp._trigger_message_data is not None

    await cp.stop_when_quiet(start_task)
    await ws.close()
