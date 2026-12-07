"""
State               RenewChargingStationCertificate
System under test   CSMS
Description         The ChargingStationCertificate is renewed using A02/A03
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main
Manual Action: Request the CSMS to send a Trigger Message Request with requestedMessage SignChargingStationCertificate

1. The CSMS sends a TriggerMessageRequest With requestedMessage SignChargingStationCertificate
2. The Test System sends a TriggerMessageResponse with status Accepted
3. The Test System sends a SignCertificateRequest
4. The CSMS responds with a SignCertificateResponse with status Accepted
5. The CSMS sends a CertificateSignedRequest With certificateChain <Certificate generated from the received CSR from
   step 3 and signed by the configured CSMS Root certificate> certificateType ChargingStationCertificate
6. The Test System sends a CertificateSignedResponse with status Accepted

Tool validations
* Step 1:
    Message: TriggerMessageRequest
        - requestedMessage must be SignChargingStationCertificate
* Step 4:
    Message: SignCertificateResponse
        - status must be Accepted
* Step 5:
    Message: CertificateSignedRequest
        - certificateChain <Certificate generated from the received CSR from step 3 and signed by the configured CSMS
          Root certificate>
        - certificateType must be ChargingStationCertificate
Post condition N/a
"""

import asyncio
import os

from ocpp.v201.enums import (
    CertificateSignedStatusEnumType,
    CertificateSigningUseEnumType,
    TriggerMessageStatusEnumType,
)

from tzi_charge_point import TziChargePoint
from trigger import trigger_v201
from utils import station_csr, station_serial_number, validate_signed_certificate

CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])
# The configured CSMS Root certificate (utils.configured_certificate('CSMSRootCertificate'))
TLS_CA_CERT = os.environ['TLS_CA_CERT']


async def renew_charging_station_certificate(cp: TziChargePoint):
    """Returns (certificate chain in PEM, private key): the renewed Charging Station certificate and the key of the
    CSR it was generated from. The CSR is the station's (utils.station_csr): its CN is the station's serial number."""
    # Manual Action: Request the CSMS to send a Trigger Message Request with requestedMessage
    #                SignChargingStationCertificate
    # 1. The CSMS sends a TriggerMessageRequest With requestedMessage SignChargingStationCertificate
    # 2. The Test System sends a TriggerMessageResponse with status Accepted
    cp._trigger_message_response_status = TriggerMessageStatusEnumType.accepted
    await cp.wait_for_request(cp._received_trigger_message, trigger_v201(
        cp.id, 'trigger-message', {'requestedMessage': 'SignChargingStationCertificate'}))
    # Tool validation step 1: requestedMessage must be SignChargingStationCertificate
    assert cp._trigger_message_data == 'SignChargingStationCertificate', \
        f"Expected TriggerMessageRequest.requestedMessage SignChargingStationCertificate, " \
        f"got {cp._trigger_message_data}"

    # 3. The Test System sends a SignCertificateRequest
    # 4. The CSMS responds with a SignCertificateResponse with status Accepted
    csr, private_key = station_csr(station_serial_number())
    cp._certificate_signed_response_status = CertificateSignedStatusEnumType.accepted
    cp._received_certificate_signed.clear()
    sign_response = await cp.send_sign_certificate_request(
        csr=csr, certificate_type=CertificateSigningUseEnumType.charging_station_certificate)
    assert sign_response is not None, "No SignCertificateResponse"
    # Tool validation step 4: status must be Accepted
    assert sign_response.status == 'Accepted', \
        f"Expected SignCertificateResponse.status Accepted, got {sign_response.status}"

    # 5. The CSMS sends a CertificateSignedRequest
    # 6. The Test System sends a CertificateSignedResponse with status Accepted
    try:
        await asyncio.wait_for(cp._received_certificate_signed.wait(), timeout=CSMS_ACTION_TIMEOUT)
    except asyncio.TimeoutError:
        raise AssertionError(f"The CSMS sent no CertificateSignedRequest within {CSMS_ACTION_TIMEOUT} s") from None
    certificate_signed = cp._certificate_signed_data
    # Tool validations step 5: certificateType must be ChargingStationCertificate; certificateChain: the certificate
    # generated from the CSR of step 3 and signed by the configured CSMS Root certificate
    assert certificate_signed['certificate_type'] == 'ChargingStationCertificate', \
        f"Expected CertificateSignedRequest.certificateType ChargingStationCertificate, " \
        f"got {certificate_signed['certificate_type']}"
    validate_signed_certificate(certificate_signed['certificate_chain'], private_key, TLS_CA_CERT)
    return certificate_signed['certificate_chain'], private_key
