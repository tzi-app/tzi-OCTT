"""
Test case name      Secure Firmware Update - Unable to download/install firmware with ongoing transaction -
                    AllowNewSessionsPendingFirmwareUpdate is false
Test case Id        TC_L_13_CSMS
Use case Id(s)      L01
Requirement(s)      L01.FR.01,L01.FR.11
System under test   CSMS

Requirement Details:
    L01.FR.01: The Charging Station SHALL send a FirmwareStatusNotificationRequest message to the CSMS with this new status. What reason to use is described in the description of FirmwareStatusEnumType.
        Precondition: Whenever the Charging Station enters a new state in the firmware update process.
    L01.FR.11: For security purposes the CSMS SHALL include the Firmware Signing certificate (see Keys used in OCPP) in the UpdateFirmwareRequest.

Description         The CSMS is able to request the Charging Station to securely download and install a new firmware by
                    sending an UpdateFirmwareRequest with a signingCertificate.
Purpose             To verify if the CSMS is able to handle a Charging Station setting connectors to Unavailable while
                    preparing a firmware update when there is a transaction ongoing.
Prerequisite(s)     The CSMS is able to request a new firmware update when there is a transaction ongoing on the
                    Charging Station.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The CSMS sends a UpdateFirmwareRequest
2. The Test System responds with a UpdateFirmwareResponse With status Accepted
3. The Test System sends a FirmwareStatusNotificationRequest. With status DownloadScheduled
4. The CSMS responds with a FirmwareStatusNotificationResponse.
5. The Test System notifies the CSMS about the state change of all connectors that don't have a running transaction.
    Message: StatusNotificationRequest
        connectorStatus Unavailable
    Message: NotifyEventRequest
        trigger Delta
        actualValue "Unavailable"
        component.name "Connector"
        variable.name "AvailabilityState"
6. The CSMS responds accordingly.
7. Execute Reusable State StopAuthorized
    Note(s) Wait <configured transaction duration> before executing this step
8. Execute Reusable State EVConnectedPostSession
9. Execute Reusable State EVDisconnected
10. The Test System sends a FirmwareStatusNotificationRequest. With status Downloading
    Note(s):
    - This step will be executed after the given retrieveDateTime from step 1 has been reached.
11. The CSMS responds with a FirmwareStatusNotificationResponse.
12. The Test System sends a FirmwareStatusNotificationRequest. With status Downloaded
13. The CSMS responds with a FirmwareStatusNotificationResponse.
14. The Test System sends a FirmwareStatusNotificationRequest. With status SignatureVerified
15. The CSMS responds with a FirmwareStatusNotificationResponse.
16. The Test System sends a FirmwareStatusNotificationRequest. With status Installing
17. The CSMS responds with a FirmwareStatusNotificationResponse.
18. The Test System sends a FirmwareStatusNotificationRequest. With status InstallRebooting
19. The CSMS responds with a FirmwareStatusNotificationResponse.
20. The Test System sends a BootNotificationRequest With reason FirmwareUpdate
21. The CSMS responds with a BootNotificationResponse
22. The Test System notifies the CSMS about the current state of all connectors.
    Message: StatusNotificationRequest
        connectorStatus Available
    Message: NotifyEventRequest
        trigger Delta
        actualValue "Available"
        component.name "Connector"
        variable.name "AvailabilityState"
23. The CSMS responds accordingly.
24. The Test System sends a FirmwareStatusNotificationRequest. With status Installed
25. The CSMS responds with a FirmwareStatusNotificationResponse.

Tool validations
* Step 1:
    Message UpdateFirmwareRequest
    - firmware.signingCertificate <configured signingCertificate>
* Step 19:
    Message BootNotificationResponse
    - status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: in step 9 (EVDisconnected) the connector becomes Unavailable, not Available: the firmware
update is still pending, and AllowNewSessionsPendingFirmwareUpdate is false (general pre-condition), so "Until the
firmware is installed, any EVSE that becomes available SHALL be set to UNAVAILABLE" (L01.FR.07).
After the FirmwareStatusNotificationRequest with status Installed (step 24), the Test System also sends a
SecurityEventNotificationRequest with type FirmwareUpdated, which the CSMS responds to. The test case has no such step,
but a Charging Station that has installed the new firmware SHALL send it (L01.FR.31).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of security profile 1, at which the station connects
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station checks the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN              - <Configured valid_idtoken_idtoken>, the idToken of the transaction (Authorized,
                                  StopAuthorized), which the CSMS accepts (default AABBCC01)
    VALID_ID_TOKEN_TYPE         - <Configured valid_idtoken_type> (default ISO14443)
    TRANSACTION_DURATION        - <configured transaction duration>, in seconds: the wait before step 7, StopAuthorized
                                  (default 5)
    CONFIGURED_EVSE_ID          - <Configured evseId>, the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID     - <Configured connectorId>, the connector of the transaction, and of each EVSE in steps
                                  5 and 22 (default 1)
    CONFIGURED_NUMBER_OF_EVSES  - the number of EVSEs, each with one connector: step 5 reports the connectors of the
                                  EVSEs without the transaction (none by default), step 22 all of them (default 1)
    <configured signingCertificate> is made for the test run (utils.py).
"""
import asyncio
import os
from datetime import datetime, timezone

import pytest

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType,
    ConnectorStatusEnumType,
    FirmwareStatusEnumType,
    ReasonEnumType,
    TransactionEventEnumType,
    TriggerReasonEnumType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.ev_connected_post_session import ev_connected_post_session
from reusable_states.stop_authorized import stop_authorized
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from trigger import send_call
from utils import firmware_signature, firmware_signing_certificate, get_basic_auth_headers, now_iso, same_certificate

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


def seconds_until(date_time):
    """The seconds from now until an OCPP dateTime; negative once it has passed. A dateTime without an offset is
    taken as UTC."""
    moment = datetime.fromisoformat(date_time.upper().replace('Z', '+00:00'))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (moment - datetime.now(timezone.utc)).total_seconds()


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_l_13(connection):
    """Secure Firmware Update - Unable to download/install firmware with ongoing transaction."""
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted runs Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # Prerequisite: The CSMS is able to request a new firmware update when there is a transaction ongoing.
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
    # Tool validation step 1: firmware.signingCertificate <configured signingCertificate>
    assert same_certificate(firmware.get('signing_certificate'), firmware_signing_certificate()), \
        "Step 1: UpdateFirmwareRequest firmware.signingCertificate is not the configured signingCertificate"
    retrieve_date_time = firmware['retrieve_date_time']

    # 3. The Test System sends a FirmwareStatusNotificationRequest. With status DownloadScheduled: it does not
    #    download while it is busy charging (L01.FR.13). Every FirmwareStatusNotificationRequest of the update carries
    #    its requestId (L01.FR.10, L01.FR.20).
    # 4. The CSMS responds with a FirmwareStatusNotificationResponse.
    await cp.send_firmware_status_notification_request(FirmwareStatusEnumType.download_scheduled)

    # 5. The Test System notifies the CSMS about the state change of all connectors that don't have a running
    #    transaction: StatusNotificationRequest connectorStatus Unavailable, NotifyEventRequest trigger Delta,
    #    actualValue "Unavailable", component.name "Connector", variable.name "AvailabilityState". The transaction runs
    #    on <Configured evseId>: these are the connectors of the other EVSEs (L01.FR.07).
    # 6. The CSMS responds accordingly.
    for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1):
        if evse_id != CONFIGURED_EVSE_ID:
            await cp.send_connector_status(ConnectorStatusEnumType.unavailable, evse_id=evse_id)

    # 7. Execute Reusable State StopAuthorized. Note(s): Wait <configured transaction duration> before executing this
    #    step (the state waits it).
    await stop_authorized(cp, transaction_id, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)

    # 8. Execute Reusable State EVConnectedPostSession
    await ev_connected_post_session(cp, transaction_id)

    # 9. Execute Reusable State EVDisconnected:
    #    1. The Test System notifies the CSMS about the status change of the connector: StatusNotificationRequest and
    #       NotifyEventRequest (trigger Delta, component.name Connector, variable.name AvailabilityState), here with
    #       Unavailable instead of Available: until the firmware is installed, an EVSE that becomes available SHALL be
    #       set to UNAVAILABLE (L01.FR.07)
    #    2. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.unavailable)
    #    3. The Test System sends a TransactionEventRequest With triggerReason is EVCommunicationLost,
    #       transactionInfo.chargingState is Idle, transactionInfo.stoppedReason is EVDisconnected, eventType is Ended
    #    4. The CSMS responds with a TransactionEventResponse
    await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.ended,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateEnumType.idle,
            'stopped_reason': ReasonEnumType.ev_disconnected,
        },
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
    ))

    # 10. The Test System sends a FirmwareStatusNotificationRequest. With status Downloading
    #     Note(s): This step will be executed after the given retrieveDateTime from step 1 has been reached.
    # 11.-19. The CSMS responds with a FirmwareStatusNotificationResponse; then the same for Downloaded,
    #     SignatureVerified, Installing and InstallRebooting.
    await asyncio.sleep(max(0.0, seconds_until(retrieve_date_time)))
    for status in (FirmwareStatusEnumType.downloading, FirmwareStatusEnumType.downloaded,
                   FirmwareStatusEnumType.signature_verified, FirmwareStatusEnumType.installing,
                   FirmwareStatusEnumType.install_rebooting):
        await cp.send_firmware_status_notification_request(status)

    # 20. The Test System sends a BootNotificationRequest With reason FirmwareUpdate
    # 21. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason='FirmwareUpdate')
    # Tool validation "step 19" (of the BootNotificationResponse, which is step 21): status Accepted
    assert boot_response.status == 'Accepted', \
        f"Step 21: expected BootNotificationResponse status Accepted, got {boot_response.status}"

    # 22. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest
    #     connectorStatus Available, NotifyEventRequest trigger Delta, actualValue "Available", component.name
    #     "Connector", variable.name "AvailabilityState"
    # 23. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    # 24. The Test System sends a FirmwareStatusNotificationRequest. With status Installed
    # 25. The CSMS responds with a FirmwareStatusNotificationResponse.
    await cp.send_firmware_status_notification_request(FirmwareStatusEnumType.installed)

    # Following the specification: the Test System sends a SecurityEventNotificationRequest with type FirmwareUpdated
    # after Installed (L01.FR.31), a step that the test case does not have. The CSMS responds with a
    # SecurityEventNotificationResponse.
    response = await cp.send_security_event_notification('FirmwareUpdated', now_iso())
    assert response is not None, "No SecurityEventNotificationResponse to the FirmwareUpdated security event"

    await cp.stop_when_quiet(start_task)
