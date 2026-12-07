"""
Test case name      Secure Firmware Update - Installation successful
Test case Id        TC_L_01_CSMS
Use case Id(s)      L01
Requirement(s)      L01.FR.01,L01.FR.11,L01.FR.15
System under test   CSMS

Requirement Details:
    L01.FR.01: The Charging Station SHALL send a FirmwareStatusNotificationRequest message to the CSMS with this new status. What reason to use is described in the description of FirmwareStatusEnumType.
        Precondition: Whenever the Charging Station enters a new state in the firmware update process.
    L01.FR.11: For security purposes the CSMS SHALL include the Firmware Signing certificate (see Keys used in OCPP) in the UpdateFirmwareRequest.
    L01.FR.15: The Charging Station SHALL send a FirmwareStatusNotificationRequest with status InstallRebooting, before rebooting.
        Precondition: When a Charging Station needs to reboot before installing the downloaded firmware.

Description         The CSMS is able to request the Charging Station to securely download and install a new firmware by
                    sending an UpdateFirmwareRequest with a signingCertificate.
Purpose             To verify if the CSMS is able to request the Charging Station to securely download and install a new
                    firmware.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a UpdateFirmwareRequest
2. The Test System responds with a UpdateFirmwareResponse With status Accepted
3. The Test System sends a FirmwareStatusNotificationRequest. With status Downloading
4. The CSMS responds with a FirmwareStatusNotificationResponse.
5. The Test System sends a FirmwareStatusNotificationRequest. With status Downloaded
6. The CSMS responds with a FirmwareStatusNotificationResponse.
7. The Test System sends a FirmwareStatusNotificationRequest. With status SignatureVerified
8. The CSMS responds with a FirmwareStatusNotificationResponse.
9. The Test System sends a FirmwareStatusNotificationRequest. With status Installing
10. The CSMS responds with a FirmwareStatusNotificationResponse.
11. The Test System sends a FirmwareStatusNotificationRequest. With status InstallRebooting
12. The CSMS responds with a FirmwareStatusNotificationResponse.
13. The Test System sends a BootNotificationRequest With reason FirmwareUpdate
14. The CSMS responds with a BootNotificationResponse
15. The Test System notifies the CSMS about the current state of all connectors.
    Message: StatusNotificationRequest
        connectorStatus Available
    Message: NotifyEventRequest
        trigger Delta
        actualValue "Available"
        component.name "Connector"
        variable.name "AvailabilityState"
16. The CSMS responds accordingly.
17. The Test System sends a FirmwareStatusNotificationRequest. With status Installed
18. The CSMS responds with a FirmwareStatusNotificationResponse.

Tool validations
* Step 1:
    Message UpdateFirmwareRequest
    - firmware.signingCertificate <Configured signingCertificate>
    - firmware.signature <Configured signature>
* Step 14:
    Message BootNotificationResponse
    - status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: after the FirmwareStatusNotificationRequest with status Installed (step 17), the Test
System also sends a SecurityEventNotificationRequest with type FirmwareUpdated, which the CSMS responds to. The test
case has no such step, but a Charging Station that has installed the new firmware SHALL send it (L01.FR.31).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of security profile 1, at which the station connects
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station checks the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE in step 15 (default 1)
    CONFIGURED_NUMBER_OF_EVSES  - the number of EVSEs whose connector step 15 reports (default 1)
    <Configured signingCertificate> and <Configured signature> are made for the test run (utils.py).
"""
import asyncio
import os

import pytest

from ocpp.v201.enums import ConnectorStatusEnumType, FirmwareStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import firmware_signature, firmware_signing_certificate, get_basic_auth_headers, now_iso, same_certificate

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_l_01(connection):
    """Secure Firmware Update - Installation successful."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a UpdateFirmwareRequest (Manual Action: the trigger API makes the CSMS send it)
    # 2. The Test System responds with a UpdateFirmwareResponse With status Accepted
    await cp.wait_for_request(cp._received_update_firmware, send_call(cp.id, 'UpdateFirmware', {
        'requestId': 1,
        'firmware': {
            'location': 'https://example.com/firmware-v2.0.bin',
            'retrieveDateTime': now_iso(),
            'signingCertificate': firmware_signing_certificate(),
            'signature': firmware_signature(),
        },
    }))
    firmware = cp._update_firmware_data['firmware']
    # Tool validation step 1: firmware.signingCertificate <Configured signingCertificate>, firmware.signature
    # <Configured signature>
    assert same_certificate(firmware.get('signing_certificate'), firmware_signing_certificate()), \
        "Step 1: UpdateFirmwareRequest firmware.signingCertificate is not the configured signingCertificate"
    assert firmware.get('signature') == firmware_signature(), \
        "Step 1: UpdateFirmwareRequest firmware.signature is not the configured signature"

    # 3.-12. The Test System sends a FirmwareStatusNotificationRequest with status Downloading, Downloaded,
    # SignatureVerified, Installing and InstallRebooting; the CSMS responds to each with a
    # FirmwareStatusNotificationResponse. Each carries the requestId of the update (L01.FR.10, L01.FR.20).
    for status in (FirmwareStatusEnumType.downloading, FirmwareStatusEnumType.downloaded,
                   FirmwareStatusEnumType.signature_verified, FirmwareStatusEnumType.installing,
                   FirmwareStatusEnumType.install_rebooting):
        await cp.send_firmware_status_notification_request(status)

    # 13. The Test System sends a BootNotificationRequest With reason FirmwareUpdate
    # 14. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason='FirmwareUpdate')
    # Tool validation step 14: status Accepted
    assert boot_response.status == 'Accepted', \
        f"Step 14: expected BootNotificationResponse status Accepted, got {boot_response.status}"

    # 15. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest
    #     connectorStatus Available, NotifyEventRequest trigger Delta, actualValue "Available", component.name
    #     "Connector", variable.name "AvailabilityState"
    # 16. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    # 17. The Test System sends a FirmwareStatusNotificationRequest. With status Installed
    # 18. The CSMS responds with a FirmwareStatusNotificationResponse.
    await cp.send_firmware_status_notification_request(FirmwareStatusEnumType.installed)

    # Following the specification: the Test System sends a SecurityEventNotificationRequest with type FirmwareUpdated
    # after Installed (L01.FR.31), a step that the test case does not have. The CSMS responds with a
    # SecurityEventNotificationResponse.
    response = await cp.send_security_event_notification('FirmwareUpdated', now_iso())
    assert response is not None, "No SecurityEventNotificationResponse to the FirmwareUpdated security event"

    await cp.stop_when_quiet(start_task)
