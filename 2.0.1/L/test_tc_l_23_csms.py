"""
Test case name      Unpublish Firmware - Download Ongoing
Test case Id        TC_L_23_CSMS
Use case Id(s)      L04
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         Stop serving a firmware update to connected Charging Stations.
Purpose             To verify if the CSMS is able to unpublish a firmware on the local controller as described at the
                    OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a UnpublishFirmwareRequest
2. The Test System responds with a UnpublishFirmwareResponse with status DownloadOngoing

Tool validations
- N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of security profile 1, at which the station connects
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station checks the CSMS's server certificate with, at a wss://
                              address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
"""
import asyncio
import hashlib
import os

import pytest

from ocpp.v201.enums import UnpublishFirmwareStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# UnpublishFirmwareRequest.checksum: "The MD5 checksum over the entire firmware file as a hexadecimal string of length
# 32", here of the test firmware that the publish tests publish
FIRMWARE_CHECKSUM = hashlib.md5(b'tzi-OCTT test firmware').hexdigest()


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_l_23(connection):
    """Unpublish Firmware - Download Ongoing."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._unpublish_firmware_response_status = UnpublishFirmwareStatusEnumType.download_ongoing
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a UnpublishFirmwareRequest (Manual Action: the trigger API makes the CSMS send it)
    # 2. The Test System responds with a UnpublishFirmwareResponse with status DownloadOngoing
    await cp.wait_for_request(cp._received_unpublish_firmware,
                              send_call(cp.id, 'UnpublishFirmware', {'checksum': FIRMWARE_CHECKSUM}))

    await cp.stop_when_quiet(start_task)
