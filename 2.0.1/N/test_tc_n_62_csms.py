"""
TC_N_62 - Clear Customer Information - Clear and report - customerIdentifier
Use case: N10 | Requirements: N10.FR.08
N10.FR.08: The CSMS SHALL include a reference to a customer by including either an idToken, customerCertificate or customerIdentifier in the CustomerInformationRequest.
System under test: CSMS

Description:
    CSMS sends a message to the Charging Station to clear and retrieve raw
    customer information using customerIdentifier.

Prerequisites:
    The CSMS supports retrieving/deleting CustomerInformation - CustomerIdentifier

Purpose:
    To test that CSMS supports sending a CustomerInformationRequest with
    report=true, clear=true and a customerIdentifier, and that the CSMS
    correctly handles the NotifyCustomerInformation sent back by the
    Charging Station.

Main:
    1. CSMS sends CustomerInformationRequest (report=true, clear=true,
       customerIdentifier="OpenChargeAlliance")
    2. OCTT responds CustomerInformationResponse (status = Accepted)
    3. OCTT sends NotifyCustomerInformationRequest
    4. CSMS responds NotifyCustomerInformationResponse

Tool validations:
    * Step 1: CustomerInformationRequest with report = true, clear = true,
              customerIdentifier = "OpenChargeAlliance"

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
async def test_tc_n_62():
    """Clear Customer Information - Clear and report - customerIdentifier."""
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

    # Trigger CSMS to send CustomerInformationRequest
    await send_call(cp_id, "CustomerInformation", {
        "requestId": 1,
        "report": True,
        "clear": True,
        "customerIdentifier": "OpenChargeAlliance",
    })

    # Step 1-2: Wait for CSMS to send CustomerInformationRequest
    await asyncio.wait_for(
        cp._received_customer_information.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )

    data = cp._customer_information_data
    assert data is not None, "CustomerInformationRequest data must be present"

    # Validate report=true, clear=true
    assert data['report'] is True, f"Expected report=True, got {data['report']}"
    assert data['clear'] is True, f"Expected clear=True, got {data['clear']}"

    # Validate customerIdentifier
    assert data['customer_identifier'] == "OpenChargeAlliance", \
        f"Expected customerIdentifier='OpenChargeAlliance', got {data['customer_identifier']}"

    # Tool validation: idToken is omitted
    assert data.get('id_token') is None, \
        f"Expected idToken to be omitted, got {data.get('id_token')}"

    # Tool validation: customerCertificate is omitted
    assert data.get('customer_certificate') is None, \
        f"Expected customerCertificate to be omitted, got {data.get('customer_certificate')}"

    request_id = data['request_id']

    logging.info("TC_N_62 step 1-2 completed: CustomerInformationResponse Accepted")

    # Step 3-4: OCTT sends NotifyCustomerInformationRequest
    await cp.send_notify_customer_information(
        data="Customer information data for OpenChargeAlliance.",
        seq_no=0,
        request_id=request_id,
    )

    logging.info("TC_N_62 completed successfully")
    await cp.stop_when_quiet(start_task)
    await ws.close()
