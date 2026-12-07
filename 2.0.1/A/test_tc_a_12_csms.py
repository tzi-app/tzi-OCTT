"""
Test case name      Update Charging Station Certificate by request of CSMS - Success - V2G Certificate
Test case Id        TC_A_12_CSMS
Use case Id(s)      A02 & F06
Requirement(s)      A02.FR.11, F06.FR.01
System under test   CSMS

Requirement Details:
    A02.FR.11: The CSMS SHALL set status to Accepted in the SignCertificateResponse.
        Precondition: Upon receipt of a SignCertificateRequest AND It is able to process the request
    F06.FR.01: In the TriggerMessageRequest message, the CSMS SHALL indicate which message(s) it wishes to receive.

Description         The CSMS is able to request the Charging Station to update its charging station certificate using
                    the TriggerMessageRequest message.
Purpose             To verify if the CSMS is able to request the Charging Station to update its V2G Certificate.
Prerequisite(s)     The CSMS supports ISO 15118.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a TriggerMessageRequest
2. The Test System responds with a TriggerMessageResponse
   With status Accepted
3. The Test System sends a SignCertificateRequest
   With csr Generated CSR based on:
   - <Configured Country>
   - <Configured Organization>
   - <Configured OrganizationalUnit>
   certificateType V2GCertificate
4. The CSMS responds with a SignCertificateResponse
5. The CSMS sends a CertificateSignedRequest
6. The Test System responds with a CertificateSignedResponse
   With status Accepted

Tool validations
* Step 1:
    Message: TriggerMessageRequest
    - requestedMessage SignV2GCertificate
* Step 4:
    Message: SignCertificateResponse
    - status Accepted
* Step 5:
    Message: CertificateSignedRequest
    - certificateChain <Certificate generated from the received CSR from step 3 and signed by the V2G Root or SubCA
      certificate from the configured V2G certificate chain>
    NOTE: The Test System will validate the certificate, but if the following validation fail, the testcase will NOT
    FAIL, because generating the certificate is probably not be done by the CSMS.
    - The key must be at least 224 bits long.
    - The received certificate must be transmitted in the X.509 format encoded in Privacy-Enhanced Mail (PEM) format.

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                        - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP3                    - the address of the CSMS for security profile 3, the station's profile
                                          (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                         - the CA certificate that the station verifies the CSMS's server certificate
                                          with (default certs/ca.pem)
    CP201_SP3                           - the station's identity, a station of security profile 3. It is also the CN of
                                          the CSR of step 3, as the station's SeccId (default CP202_SP3)
    TLS_CLIENT_CERT                     - the station's client certificate (default certs/client.pem)
    TLS_CLIENT_KEY                      - the key of TLS_CLIENT_CERT (default certs/client.key)
    CONFIGURED_CSR_COUNTRY              - <Configured Country>, of the CSR of step 3 (default NL)
    CONFIGURED_CSR_ORGANIZATION         - <Configured Organization>, of the CSR of step 3 (default TZI Test)
    CONFIGURED_CSR_ORGANIZATIONAL_UNIT  - <Configured OrganizationalUnit>, of the CSR of step 3 (default OCTT)
    CONFIGURED_V2G_ROOT_CERT            - the V2G Root certificate of the configured V2G certificate chain, which the
                                          certificate of step 5 leads to (default certs/v2g_root_ca.pem)
    CONFIGURED_V2G_SUB_CA_CERTS         - the SubCA certificates of that chain that are not in the certificateChain of
                                          step 5, comma separated (empty when it has them all)
                                          (default certs/contract_sub_ca.pem)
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
from utils import create_ssl_context, station_csr, connect_station, validate_signed_certificate
from utils import station_url, validate_cert_key_size, validate_cert_x509_pem

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
SECURITY_PROFILE_3_CP = os.environ['CP201_SP3']
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])
# The configured V2G certificate chain: its root certificate, and its sub-CA certificates
V2G_ROOT_CERT = os.environ['CONFIGURED_V2G_ROOT_CERT']
V2G_SUB_CA_CERTS = [path for path in os.environ['CONFIGURED_V2G_SUB_CA_CERTS'].split(',') if path]


def report_certificate_properties(certificates):
    """The validations of step 5 that do NOT fail the test case: the key must be at least 224 bits long, and the
    certificate must be X.509 in PEM. A violation is logged as a warning."""
    from cryptography.hazmat.primitives.serialization import Encoding

    for certificate in certificates:
        try:
            validate_cert_key_size(certificate.public_bytes(Encoding.DER))
            validate_cert_x509_pem(certificate.public_bytes(Encoding.DER))
        except AssertionError as violation:
            logging.warning(f"Certificate {certificate.subject.rfc4514_string()}: {violation}")


@pytest.mark.asyncio
async def test_tc_a_12():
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
    cp._certificate_signed_response_status = CertificateSignedStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a TriggerMessageRequest: the trigger API asks the CSMS for one with SignV2GCertificate
    # 2. The Test System responds with a TriggerMessageResponse with status Accepted
    cp._trigger_message_response_status = TriggerMessageStatusEnumType.accepted
    await cp.wait_for_request(cp._received_trigger_message, trigger_v201(cp_id, 'trigger-message', {
        'requestedMessage': 'SignV2GCertificate',
    }))
    # Tool validation step 1: requestedMessage SignV2GCertificate
    assert cp._trigger_message_data == 'SignV2GCertificate', \
        f"Expected requestedMessage SignV2GCertificate, got: {cp._trigger_message_data}"

    # 3. The Test System sends a SignCertificateRequest with a csr based on the configured Country, Organization and
    #    OrganizationalUnit, and certificateType V2GCertificate. Its CN is the station ID, which stands for the
    #    station's SeccId (A02, alternative scenario SignV2GCertificate, 2.4).
    # 4. The CSMS responds with a SignCertificateResponse
    csr_pem, private_key = station_csr(cp_id)
    cp._received_certificate_signed.clear()
    sign_response = await cp.send_sign_certificate_request(
        csr=csr_pem,
        certificate_type=CertificateSigningUseEnumType.v2g_certificate,
    )
    # Tool validation step 4: status Accepted
    assert sign_response.status == GenericStatusEnumType.accepted, \
        f"Expected SignCertificateResponse Accepted, got: {sign_response.status}"

    # 5. The CSMS sends a CertificateSignedRequest
    # 6. The Test System responds with a CertificateSignedResponse with status Accepted
    try:
        await asyncio.wait_for(cp._received_certificate_signed.wait(), timeout=CSMS_ACTION_TIMEOUT)
    except asyncio.TimeoutError:
        pytest.fail(f"The CSMS sent no CertificateSignedRequest within {CSMS_ACTION_TIMEOUT} s")

    # Tool validation step 5: certificateChain: the certificate generated from the received CSR from step 3 and
    # signed by the V2G Root or SubCA certificate from the configured V2G certificate chain
    certificates = validate_signed_certificate(
        cp._certificate_signed_data['certificate_chain'], private_key, V2G_ROOT_CERT,
        sub_ca_certificate_paths=V2G_SUB_CA_CERTS)
    # The key length and the X.509 PEM format are validated as well, but they do NOT fail the test case.
    report_certificate_properties(certificates)

    await cp.stop_when_quiet(start_task)
    await ws.close()
