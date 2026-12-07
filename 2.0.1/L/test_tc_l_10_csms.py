"""
Test case name      Secure Firmware Update - AcceptedCanceled
Test case Id        TC_L_10_CSMS
Use case Id(s)      L01
Requirement(s)      L01.FR.01,L01.FR.11,L01.FR.24
System under test   CSMS

Requirement Details:
    L01.FR.01: The Charging Station SHALL send a FirmwareStatusNotificationRequest message to the CSMS with this new status. What reason to use is described in the description of FirmwareStatusEnumType.
        Precondition: Whenever the Charging Station enters a new state in the firmware update process.
    L01.FR.11: For security purposes the CSMS SHALL include the Firmware Signing certificate (see Keys used in OCPP) in the UpdateFirmwareRequest.
    L01.FR.24: The Charging Station SHOULD cancel the ongoing firmware update AND respond with status AcceptedCanceled.
        Precondition: When a Charging Station is installing new Firmware OR is going to install new Firmware, but has received an UpdateFirmware command to install it at a later time AND the Charging Station receives a new UpdateFirmwareRequest

Description         The CSMS is able to request the Charging Station to securely download and install a new firmware by
                    sending an UpdateFirmwareRequest with a signingCertificate.
Purpose             To verify if the CSMS is able to handle a Charging Station reporting an ongoing installation of a
                    firmware was canceled and it is now starting the new firmware update.
Prerequisite(s)     The CSMS is able to request a new firmware update, while there is already one ongoing on the
                    Charging Station.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a UpdateFirmwareRequest
2. The Test System responds with a UpdateFirmwareResponse With status Accepted
3. The Test System sends a FirmwareStatusNotificationRequest. With status Downloading
4. The CSMS responds with a FirmwareStatusNotificationResponse.
5. The CSMS sends a UpdateFirmwareRequest
6. The Test System responds with a UpdateFirmwareResponse With status AcceptedCanceled
7. The Test System sends a FirmwareStatusNotificationRequest. With status Downloading
8. The CSMS responds with a FirmwareStatusNotificationResponse.
9. The Test System sends a FirmwareStatusNotificationRequest. With status Downloaded
10. The CSMS responds with a FirmwareStatusNotificationResponse.
11. The Test System sends a FirmwareStatusNotificationRequest. With status SignatureVerified
12. The CSMS responds with a FirmwareStatusNotificationResponse.
13. The Test System sends a FirmwareStatusNotificationRequest. With status Installing
14. The CSMS responds with a FirmwareStatusNotificationResponse.
15. The Test System sends a FirmwareStatusNotificationRequest. With status InstallRebooting
16. The CSMS responds with a FirmwareStatusNotificationResponse.
17. The Test System sends a BootNotificationRequest With reason FirmwareUpdate
18. The CSMS responds with a BootNotificationResponse
19. The Test System notifies the CSMS about the current state of all connectors.
    Message: StatusNotificationRequest
        connectorStatus Available
    Message: NotifyEventRequest
        trigger Delta
        actualValue "Available"
        component.name "Connector"
        variable.name "AvailabilityState"
20. The CSMS responds accordingly.
21. The Test System sends a FirmwareStatusNotificationRequest. With status Installed
22. The CSMS responds with a FirmwareStatusNotificationResponse.

Tool validations
* Step 18:
    Message BootNotificationResponse
    - status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: after the FirmwareStatusNotificationRequest with status Installed (step 21), the Test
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
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE in step 19 (default 1)
    CONFIGURED_NUMBER_OF_EVSES  - the number of EVSEs whose connector step 19 reports (default 1)
"""
import asyncio
import os

import pytest

from ocpp.v201.enums import ConnectorStatusEnumType, FirmwareStatusEnumType, UpdateFirmwareStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import firmware_signature, firmware_signing_certificate, get_basic_auth_headers, now_iso

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


def update_firmware(cp, request_id, location):
    """The Manual Action that makes the CSMS send an UpdateFirmwareRequest for the firmware at `location`."""
    return send_call(cp.id, 'UpdateFirmware', {
        'requestId': request_id,
        'firmware': {
            'location': location,
            'retrieveDateTime': now_iso(),
            'signingCertificate': firmware_signing_certificate(),
            'signature': firmware_signature(),
        },
    })


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_l_10(connection):
    """Secure Firmware Update - AcceptedCanceled."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a UpdateFirmwareRequest (Manual Action: the trigger API makes the CSMS send it)
    # 2. The Test System responds with a UpdateFirmwareResponse With status Accepted
    await cp.wait_for_request(cp._received_update_firmware,
                              update_firmware(cp, 1, 'https://example.com/firmware-v1.0.bin'))

    # 3. The Test System sends a FirmwareStatusNotificationRequest. With status Downloading, with the requestId of
    #    this update (L01.FR.10, L01.FR.20)
    # 4. The CSMS responds with a FirmwareStatusNotificationResponse.
    await cp.send_firmware_status_notification_request(FirmwareStatusEnumType.downloading)

    # Prerequisite: The CSMS is able to request a new firmware update, while there is already one ongoing.
    # 5. The CSMS sends a UpdateFirmwareRequest (Manual Action)
    # 6. The Test System responds with a UpdateFirmwareResponse With status AcceptedCanceled
    cp._update_firmware_response_status = UpdateFirmwareStatusEnumType.accepted_canceled
    await cp.wait_for_request(cp._received_update_firmware,
                              update_firmware(cp, 2, 'https://example.com/firmware-v2.0.bin'))

    # 7.-16. The Test System sends a FirmwareStatusNotificationRequest with status Downloading, Downloaded,
    # SignatureVerified, Installing and InstallRebooting; the CSMS responds to each with a
    # FirmwareStatusNotificationResponse. They are about the new update: they carry its requestId, 2 (L01.FR.10).
    for status in (FirmwareStatusEnumType.downloading, FirmwareStatusEnumType.downloaded,
                   FirmwareStatusEnumType.signature_verified, FirmwareStatusEnumType.installing,
                   FirmwareStatusEnumType.install_rebooting):
        await cp.send_firmware_status_notification_request(status)

    # 17. The Test System sends a BootNotificationRequest With reason FirmwareUpdate
    # 18. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason='FirmwareUpdate')
    # Tool validation step 18: status Accepted
    assert boot_response.status == 'Accepted', \
        f"Step 18: expected BootNotificationResponse status Accepted, got {boot_response.status}"

    # 19. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest
    #     connectorStatus Available, NotifyEventRequest trigger Delta, actualValue "Available", component.name
    #     "Connector", variable.name "AvailabilityState"
    # 20. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    # 21. The Test System sends a FirmwareStatusNotificationRequest. With status Installed
    # 22. The CSMS responds with a FirmwareStatusNotificationResponse.
    await cp.send_firmware_status_notification_request(FirmwareStatusEnumType.installed)

    # Following the specification: the Test System sends a SecurityEventNotificationRequest with type FirmwareUpdated
    # after Installed (L01.FR.31), a step that the test case does not have. The CSMS responds with a
    # SecurityEventNotificationResponse.
    response = await cp.send_security_event_notification('FirmwareUpdated', now_iso())
    assert response is not None, "No SecurityEventNotificationResponse to the FirmwareUpdated security event"

    await cp.stop_when_quiet(start_task)
