"""
Test case name      Secure Firmware Update - InvalidCertificate
Test case Id        TC_L_05_CSMS
Use case Id(s)      L01
Requirement(s)      L01.FR.01
System under test   CSMS

Requirement Details:
    L01.FR.01: The Charging Station SHALL send a FirmwareStatusNotificationRequest message to the CSMS with this new status. What reason to use is described in the description of FirmwareStatusEnumType.
        Precondition: Whenever the Charging Station enters a new state in the firmware update process.

Description         The CSMS is able to request the Charging Station to securely download and install a new firmware by
                    sending an UpdateFirmwareRequest with a signingCertificate.
Purpose             To verify if the CSMS is able to handle a Charging Station reporting the firmware signing
                    certificate is invalid.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a UpdateFirmwareRequest
2. The Test System responds with a UpdateFirmwareResponse With status InvalidCertificate
3. The Test System sends a SecurityEventNotificationRequest With type is InvalidFirmwareSigningCertificate
4. The CSMS responds with a SecurityEventNotificationResponse

Tool validations
N/a

Post scenario validations:
N/a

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
import os

import pytest

from ocpp.v201.enums import UpdateFirmwareStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import firmware_signature, firmware_signing_certificate, get_basic_auth_headers, now_iso

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_l_05(connection):
    """Secure Firmware Update - InvalidCertificate."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._update_firmware_response_status = UpdateFirmwareStatusEnumType.invalid_certificate
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a UpdateFirmwareRequest (Manual Action: the trigger API makes the CSMS send it)
    # 2. The Test System responds with a UpdateFirmwareResponse With status InvalidCertificate
    await cp.wait_for_request(cp._received_update_firmware, send_call(cp.id, 'UpdateFirmware', {
        'requestId': 1,
        'firmware': {
            'location': 'https://example.com/firmware-v2.0.bin',
            'retrieveDateTime': now_iso(),
            'signingCertificate': firmware_signing_certificate(),
            'signature': firmware_signature(),
        },
    }))

    # 3. The Test System sends a SecurityEventNotificationRequest With type is InvalidFirmwareSigningCertificate
    # 4. The CSMS responds with a SecurityEventNotificationResponse
    await cp.send_security_event_notification('InvalidFirmwareSigningCertificate', now_iso())

    await cp.stop_when_quiet(start_task)
