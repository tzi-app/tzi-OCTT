"""
Test case name      Update Charging Station Certificate by request of CSMS - Invalid certificate
Test case Id        TC_A_14_CSMS
Use case Id(s)      A02
Requirement(s)      N/a
System under test   CSMS

Description         The CSMS is able to request the Charging Station to update its charging station certificate using
                    the TriggerMessageRequest message.
Purpose             To verify if the CSMS is able to handle a Charging Station rejecting the new Charging Station
                    certificate.
Prerequisite(s)     The CSMS supports security profile 3

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a TriggerMessageRequest
2. The Test System responds with a TriggerMessageResponse
   With status Accepted
3. The Test System sends a SignCertificateRequest
   With csr <Configured CSR>
   certificateType ChargingStationCertificate
4. The CSMS responds with a SignCertificateResponse
5. The CSMS sends a CertificateSignedRequest
6. The Test System responds with a CertificateSignedResponse
   With status Rejected
7. The Test System sends a SecurityEventNotificationRequest
   with type = InvalidChargingStationCertificate
8. The CSMS responds with a SecurityEventNotificationResponse

Tool validations
* Step 1:
    Message: TriggerMessageRequest
    - requestedMessage SignChargingStationCertificate
* Step 4:
    Message: SignCertificateResponse
    - status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                        - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP3                    - the address of the CSMS for security profile 3, the station's profile
                                          (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                         - the CA certificate that the station verifies the CSMS's server certificate
                                          with (default certs/ca.pem)
    CP201_SP3                           - the station's identity, a station of security profile 3 (default CP202_SP3)
    TLS_CLIENT_CERT                     - the station's client certificate. Its CN, the station's serial number, is the
                                          CN of the <Configured CSR> of step 3 (default certs/client.pem)
    TLS_CLIENT_KEY                      - the key of TLS_CLIENT_CERT (default certs/client.key)
    CONFIGURED_CSR_COUNTRY              - the country (C) of the subject of the <Configured CSR> (default NL)
    CONFIGURED_CSR_ORGANIZATION         - the organization (O) of the subject of the <Configured CSR> (default TZI Test)
    CONFIGURED_CSR_ORGANIZATIONAL_UNIT  - the organizational unit (OU) of the subject of the <Configured CSR>
                                          (default OCTT)
"""

import asyncio
import os
import time
import logging

import pytest

from ocpp.v201.enums import (
    GenericStatusEnumType, CertificateSignedStatusEnumType,
    CertificateSigningUseEnumType, TriggerMessageStatusEnumType,
)

from tzi_charge_point import TziChargePoint
from trigger import trigger_v201
from utils import create_ssl_context, station_csr, station_serial_number, now_iso, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
SECURITY_PROFILE_3_CP = os.environ['CP201_SP3']
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


@pytest.mark.asyncio
async def test_tc_a_14():
    cp_id = SECURITY_PROFILE_3_CP
    uri = station_url(cp_id)
    ssl_ctx = create_ssl_context(
        ca_cert=TLS_CA_CERT,
        client_cert=TLS_CLIENT_CERT,
        client_key=TLS_CLIENT_KEY,
    )
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        ssl=ssl_ctx,
    )

    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    # Step 6: the Test System rejects the signed certificate
    cp._certificate_signed_response_status = CertificateSignedStatusEnumType.rejected
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a TriggerMessageRequest: the trigger API asks the CSMS for one with
    #    SignChargingStationCertificate
    # 2. The Test System responds with a TriggerMessageResponse with status Accepted
    cp._trigger_message_response_status = TriggerMessageStatusEnumType.accepted
    await cp.wait_for_request(cp._received_trigger_message, trigger_v201(cp_id, 'trigger-message', {
        'requestedMessage': 'SignChargingStationCertificate',
    }))
    # Tool validation step 1: requestedMessage SignChargingStationCertificate
    assert cp._trigger_message_data == 'SignChargingStationCertificate', \
        f"Expected requestedMessage SignChargingStationCertificate, got: {cp._trigger_message_data}"

    # 3. The Test System sends a SignCertificateRequest with the <Configured CSR> and certificateType
    #    ChargingStationCertificate
    # 4. The CSMS responds with a SignCertificateResponse
    csr_pem, _ = station_csr(station_serial_number())
    cp._received_certificate_signed.clear()
    sign_response = await cp.send_sign_certificate_request(
        csr=csr_pem,
        certificate_type=CertificateSigningUseEnumType.charging_station_certificate,
    )
    # Tool validation step 4: status Accepted
    assert sign_response.status == GenericStatusEnumType.accepted, \
        f"Expected SignCertificateResponse Accepted, got: {sign_response.status}"

    # 5. The CSMS sends a CertificateSignedRequest
    # 6. The Test System responds with a CertificateSignedResponse with status Rejected
    try:
        await asyncio.wait_for(cp._received_certificate_signed.wait(), timeout=CSMS_ACTION_TIMEOUT)
    except asyncio.TimeoutError:
        pytest.fail(f"The CSMS sent no CertificateSignedRequest within {CSMS_ACTION_TIMEOUT} s")
    # No validation of step 5. A02.FR.14 only RECOMMENDS the certificateType of the SignCertificateRequest.
    certificate_type = cp._certificate_signed_data.get('certificate_type')
    if certificate_type != CertificateSigningUseEnumType.charging_station_certificate:
        logging.warning(f"CertificateSignedRequest.certificateType is {certificate_type}: A02.FR.14 recommends "
                        f"ChargingStationCertificate, the type of the SignCertificateRequest")

    # 7. The Test System sends a SecurityEventNotificationRequest with type = InvalidChargingStationCertificate
    # 8. The CSMS responds with a SecurityEventNotificationResponse
    security_event_response = await cp.send_security_event_notification(
        event_type='InvalidChargingStationCertificate',
        timestamp=now_iso(),
    )
    assert security_event_response is not None, "No SecurityEventNotificationResponse"

    await cp.stop_when_quiet(start_task)
    await ws.close()
