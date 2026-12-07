"""
Test case name      Data Transfer to the CSMS - Rejected / Unknown VendorId / Unknown MessageId
Test case Id        TC_P_02_CSMS
Use case Id(s)      P02
Requirement(s)      P02.FR.06, P02.FR.07
System under test   CSMS

Requirement Details:
    P02.FR.06: The recipient SHALL return a status UnknownVendor.
        Precondition: If the recipient of the request has no implementation for the specific vendorId.
    P02.FR.07: The recipient SHALL return status UnknownMessageId.
        Precondition: Upon receipt of DataTransferRequest and in case of a messageId mismatch (if used).

Description         The DataTransfer message to send information for functions that are not supported by OCPP.
Purpose             To verify whether the CSMS is able to handle receiving a DataTransferRequest, even if it does not
                    support any vendor-specific implementations.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a DataTransferRequest
   with vendorId <Configured vendorId>
   messageId <Configured messageId>
2. The CSMS responds with a DataTransferResponse

Tool validations
* Step 2:
Message: DataTransferResponse
- status must be UnknownVendorId OR UnknownMessageId OR Rejected (Rejected will also be allowed, because there are
implementers that like to just reject the message when the Charging Station does not support any vendor-specific
features.

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_VENDOR_ID    - <Configured vendorId> (default tzi.app)
    CONFIGURED_MESSAGE_ID   - <Configured messageId> (default TestMessage)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import DataTransferStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONFIGURED_VENDOR_ID = os.environ['CONFIGURED_VENDOR_ID']
CONFIGURED_MESSAGE_ID = os.environ['CONFIGURED_MESSAGE_ID']

ALLOWED_STATUSES = {
    DataTransferStatusEnumType.unknown_vendor_id,
    DataTransferStatusEnumType.unknown_message_id,
    DataTransferStatusEnumType.rejected,
}


@pytest.mark.asyncio
async def test_tc_p_02():
    """Data Transfer to the CSMS - Rejected / Unknown VendorId / Unknown MessageId."""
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

    # 1. The station sends a DataTransferRequest with vendorId <Configured vendorId> and messageId <Configured
    # messageId>; 2. the CSMS responds with a DataTransferResponse
    response = await cp.send_data_transfer(
        vendor_id=CONFIGURED_VENDOR_ID,
        message_id=CONFIGURED_MESSAGE_ID,
    )

    # Tool validation step 2: status UnknownVendorId, UnknownMessageId or Rejected
    assert response.status in ALLOWED_STATUSES, \
        f"Expected status UnknownVendorId, UnknownMessageId or Rejected, got {response.status}"

    logging.info(f"TC_P_02 completed: DataTransferResponse status {response.status}")
    await cp.stop_when_quiet(start_task)
    await ws.close()
