"""
Test case name      Publish Firmware - Published
Test case Id        TC_L_17_CSMS
Use case Id(s)      L03
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         The Local Controller downloads and publishes a firmware update at the specified URL. This allows the
                    CSMS to send UpdateFirmwareRequests with the URI pointing to the Local Controller, to any Charging
                    Station connected to the Local Controller. This allows the site to save bandwidth and data on the
                    WAN interface.
Purpose             To verify if the CSMS is able to publish a firmware on the local controller as described at the OCPP
                    specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a PublishFirmwareRequest
2. The Test System responds with a PublishFirmwareResponse with status Accepted
3. The Test System sends a PublishFirmwareStatusNotificationRequest with status Downloading
4. The CSMS responds with a PublishFirmwareStatusNotificationResponse
5. The Test System sends a PublishFirmwareStatusNotificationRequest with status Downloaded
6. The CSMS responds with a PublishFirmwareStatusNotificationResponse
7. The Test System sends a PublishFirmwareStatusNotificationRequest with status ChecksumVerified
8. The CSMS responds with a PublishFirmwareStatusNotificationResponse
9. The Test System sends a PublishFirmwareStatusNotificationRequest with status Published AND location <Configured
   firmware_location>
10. The CSMS responds with a PublishFirmwareStatusNotificationResponse

Tool validations
* Step 1:
    Message PublishFirmwareRequest
    - location <Configured firmware_location>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                  - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1              - the address of security profile 1, at which the station connects
                                    (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                   - the CA certificate that the station checks the CSMS's server certificate with, at a
                                    wss:// address (default certs/ca.pem)
    CP201_SP1                     - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD        - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_FIRMWARE_LOCATION  - <Configured firmware_location>: the location of the PublishFirmwareRequest that the
                                    CSMS is asked to send, which step 1 checks, and the location that step 9 reports as
                                    published (default https://firmware.example.com/tzi/firmware-2.1.0.bin)
"""
import asyncio
import hashlib
import os

import pytest

from ocpp.v201.enums import PublishFirmwareStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONFIGURED_FIRMWARE_LOCATION = os.environ['CONFIGURED_FIRMWARE_LOCATION']

# PublishFirmwareRequest.checksum: "The MD5 checksum over the entire firmware file as a hexadecimal string of length
# 32", here of the test firmware that utils.firmware_signature() signs
FIRMWARE_CHECKSUM = hashlib.md5(b'tzi-OCTT test firmware').hexdigest()


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_l_17(connection):
    """Publish Firmware - Published."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a PublishFirmwareRequest (Manual Action: the trigger API makes the CSMS send it)
    # 2. The Test System responds with a PublishFirmwareResponse with status Accepted
    await cp.wait_for_request(cp._received_publish_firmware, send_call(cp.id, 'PublishFirmware', {
        'location': CONFIGURED_FIRMWARE_LOCATION,
        'checksum': FIRMWARE_CHECKSUM,
        'requestId': 1,
    }))
    request = cp._publish_firmware_data
    # Tool validation step 1: location <Configured firmware_location>
    assert request['location'] == CONFIGURED_FIRMWARE_LOCATION, \
        f"Step 1: expected PublishFirmwareRequest location {CONFIGURED_FIRMWARE_LOCATION}, got {request['location']}"

    # 3.-8. The Test System sends a PublishFirmwareStatusNotificationRequest with status Downloading, Downloaded and
    # ChecksumVerified; the CSMS responds to each with a PublishFirmwareStatusNotificationResponse. Each carries the
    # requestId of the PublishFirmwareRequest.
    for status in (PublishFirmwareStatusEnumType.downloading, PublishFirmwareStatusEnumType.downloaded,
                   PublishFirmwareStatusEnumType.checksum_verified):
        await cp.send_publish_firmware_status_notification_request(status, request_id=request['request_id'])

    # 9. The Test System sends a PublishFirmwareStatusNotificationRequest with status Published AND location
    #    <Configured firmware_location>
    # 10. The CSMS responds with a PublishFirmwareStatusNotificationResponse
    await cp.send_publish_firmware_status_notification_request(
        PublishFirmwareStatusEnumType.published, location=[CONFIGURED_FIRMWARE_LOCATION],
        request_id=request['request_id'])

    await cp.stop_when_quiet(start_task)
