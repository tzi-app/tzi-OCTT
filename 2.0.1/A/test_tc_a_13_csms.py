"""
No official test case: Part 6 of OCPP 2.0.1 (edition 4) has no TC_A_13_CSMS. This test is described from the
specification (Part 2): use cases A02 and F06, TriggerMessageRequest with requestedMessage SignCombinedCertificate, the
SignCertificateRequest without certificateType that it triggers, and the reconnect with the new certificate
(A02.FR.08), as TC_A_11 has it.

Test case name      Update Charging Station Certificate by request of CSMS - Success - Combined Certificate
Test case Id        TC_A_13_CSMS
Use case Id(s)      A02 & F06
Requirement(s)      A02.FR.11, F06.FR.01
System under test   CSMS

Requirement Details:
    A02.FR.11: The CSMS SHALL set status to Accepted in the SignCertificateResponse.
        Precondition: Upon receipt of a SignCertificateRequest AND It is able to process the request
    F06.FR.01: In the TriggerMessageRequest message, the CSMS SHALL indicate which message(s) it wishes to receive.

Description         The CSMS requests the Charging Station to update its certificate for both the ISO 15118 connection
                    and the Charging Station to CSMS connection, with a TriggerMessageRequest for
                    SignCombinedCertificate: "To trigger a SignCertificate with certificateType:
                    ChargingStationCertificate AND V2GCertificate" (MessageTriggerEnumType).
Purpose             To verify if the CSMS is able to request the Charging Station to update its combined V2G / Charging
                    Station Certificate.
Prerequisite(s)     - The CSMS supports security profile 3
                    - The CSMS supports ISO 15118.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a TriggerMessageRequest
   With requestedMessage SignCombinedCertificate
2. The Test System responds with a TriggerMessageResponse
   With status Accepted
3. The Test System sends a SignCertificateRequest
   With csr: the CSR of a new key pair (A02.FR.02, A02.FR.03), based on the configured Country, Organization and
   OrganizationalUnit, with the station's serial number as CN (A00.FR.509, A00.FR.511)
   certificateType omitted: "When omitted the certificate is to be used for both the 15118 connection (if
   implemented) and the Charging Station to CSMS connection." (SignCertificateRequest)
4. The CSMS responds with a SignCertificateResponse
5. The CSMS sends a CertificateSignedRequest
   With certificateChain: the certificate generated from the CSR of step 3 (A02, steps 6 to 9)
6. The Test System responds with a CertificateSignedResponse
   With status Accepted
7. The Test System disconnects its current connection and reconnects to the CSMS with the new certificate: "the
   Charging Station SHALL switch to the new certificate by reconnecting the websocket and TLS connection" (A02.FR.08)
8. The CSMS accepts the incoming connection request using the new certificate.

Tool validations
* Step 1:
    Message: TriggerMessageRequest
    - requestedMessage SignCombinedCertificate (F06.FR.01)
* Step 4:
    Message: SignCertificateResponse
    - status Accepted (A02.FR.11)
* Step 5:
    Message: CertificateSignedRequest
    - certificateChain: the certificate generated from the CSR of step 3, signed by the V2G Root or a SubCA
      certificate of the configured V2G certificate chain. The certificate is the station's V2G certificate as well
      (step 1), and the Charging Station Operator may sign its Charging Station certificates in the ISO 15118
      certificate hierarchy (A00.FR.602).
    The Test System also checks the Certificate Properties that a Charging Station verifies (A02.FR.06). They do NOT
    fail the test, because the certificate is made by a certificate authority, which need not be the CSMS
    (A02.FR.04):
    - The key must be at least 224 bits long (A00.FR.503).
    - The received certificate must be transmitted in the X.509 format encoded in Privacy-Enhanced Mail (PEM) format
      (A00.FR.507).
    - The certificate must include a serial number (A00.FR.508).
    - The subject field of the certificate must contain a commonName RDN which consists of the unique serial number of
      the Charging Station (A00.FR.511).

Post scenario validations:
The Test System and the CSMS are connected.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                        - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP3                    - the address of the CSMS for security profile 3, the station's profile, also of
                                          the reconnect of step 7 (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                         - the CA certificate that the station verifies the CSMS's server certificate
                                          with (default certs/ca.pem)
    CP201_SP3                           - the station's identity, a station of security profile 3 (default CP202_SP3)
    TLS_CLIENT_CERT                     - the client certificate before step 7. Its CN is the station's serial number,
                                          the CN of the CSR of step 3. The reconnect of step 7 uses the certificate
                                          chain of step 5 and the key of step 3 instead: the CSMS accepts a client
                                          certificate of the configured V2G certificate chain (default certs/client.pem)
    TLS_CLIENT_KEY                      - the key of TLS_CLIENT_CERT (default certs/client.key)
    CONFIGURED_CSR_COUNTRY              - the configured Country (C) of the CSR of step 3 (default NL)
    CONFIGURED_CSR_ORGANIZATION         - the configured Organization (O) of the CSR of step 3 (default TZI Test)
    CONFIGURED_CSR_ORGANIZATIONAL_UNIT  - the configured OrganizationalUnit (OU) of the CSR of step 3 (default OCTT)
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
    GenericStatusEnumType, CertificateSignedStatusEnumType, TriggerMessageStatusEnumType,
)

from tzi_charge_point import TziChargePoint
from trigger import trigger_v201
from utils import create_ssl_context, station_csr, station_serial_number, connect_station, validate_signed_certificate
from utils import save_cert_chain_to_temp, save_private_key_to_temp, station_url, validate_cert_key_size
from utils import validate_cert_x509_pem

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
    """The validations of step 5 that do NOT fail the test: the key of each certificate of the chain is at least 224
    bits long and it is X.509 in PEM; the generated certificate, the first one, has a serial number and the station's
    serial number as its commonName. A violation is logged as a warning."""
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import NameOID

    for certificate in certificates:
        try:
            validate_cert_key_size(certificate.public_bytes(Encoding.DER))
            validate_cert_x509_pem(certificate.public_bytes(Encoding.DER))
        except AssertionError as violation:
            logging.warning(f"Certificate {certificate.subject.rfc4514_string()}: {violation}")

    certificate = certificates[0]
    if not certificate.serial_number:
        logging.warning(f"Certificate {certificate.subject.rfc4514_string()} has no serial number")
    common_names = [attribute.value for attribute in certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    if common_names != [station_serial_number()]:
        logging.warning(f"The commonName of the certificate is {common_names}, not the serial number of the "
                        f"Charging Station ({station_serial_number()})")


@pytest.mark.asyncio
async def test_tc_a_13():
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

    # 1. The CSMS sends a TriggerMessageRequest: the trigger API asks the CSMS for one with SignCombinedCertificate
    # 2. The Test System responds with a TriggerMessageResponse with status Accepted
    cp._trigger_message_response_status = TriggerMessageStatusEnumType.accepted
    await cp.wait_for_request(cp._received_trigger_message, trigger_v201(cp_id, 'trigger-message', {
        'requestedMessage': 'SignCombinedCertificate',
    }))
    # Tool validation step 1: requestedMessage SignCombinedCertificate (F06.FR.01)
    assert cp._trigger_message_data == 'SignCombinedCertificate', \
        f"Expected requestedMessage SignCombinedCertificate, got: {cp._trigger_message_data}"

    # 3. The Test System sends a SignCertificateRequest: the CSR of a new key pair, CN the station's serial number,
    #    without certificateType (a certificate for both the 15118 connection and the connection to the CSMS)
    # 4. The CSMS responds with a SignCertificateResponse
    csr_pem, private_key = station_csr(station_serial_number())
    cp._received_certificate_signed.clear()
    sign_response = await cp.send_sign_certificate_request(csr=csr_pem)
    # Tool validation step 4: status Accepted (A02.FR.11)
    assert sign_response.status == GenericStatusEnumType.accepted, \
        f"Expected SignCertificateResponse Accepted, got: {sign_response.status}"

    # 5. The CSMS sends a CertificateSignedRequest
    # 6. The Test System responds with a CertificateSignedResponse with status Accepted
    try:
        await asyncio.wait_for(cp._received_certificate_signed.wait(), timeout=CSMS_ACTION_TIMEOUT)
    except asyncio.TimeoutError:
        pytest.fail(f"The CSMS sent no CertificateSignedRequest within {CSMS_ACTION_TIMEOUT} s")

    # Tool validation step 5: certificateChain: the certificate generated from the CSR of step 3 and signed by the V2G
    # Root or SubCA certificate from the configured V2G certificate chain
    certificate_chain = cp._certificate_signed_data['certificate_chain']
    certificates = validate_signed_certificate(certificate_chain, private_key, V2G_ROOT_CERT,
                                               sub_ca_certificate_paths=V2G_SUB_CA_CERTS)
    # The Certificate Properties are validated as well, but they do NOT fail the test.
    report_certificate_properties(certificates)

    # 7. The Test System disconnects its current connection and reconnects to the CSMS with the new certificate: the
    #    certificate chain of step 5, with the key of the CSR of step 3 (A02.FR.08)
    await cp.stop_when_quiet(start_task)
    await ws.close()

    new_cert_path = save_cert_chain_to_temp(certificate_chain)
    new_key_path = save_private_key_to_temp(private_key)
    try:
        new_ssl_ctx = create_ssl_context(
            ca_cert=TLS_CA_CERT,
            client_cert=new_cert_path,
            client_key=new_key_path,
        )
        # 8. The CSMS accepts the incoming connection request using the new certificate.
        ws_reconnect = await connect_station(
            uri=uri,
            subprotocols=['ocpp2.0.1'],
            ssl=new_ssl_ctx,
        )
        # Post scenario validation: the Test System and the CSMS are connected.
        assert ws_reconnect.open, "CSMS must accept the connection with the new combined certificate"
        await ws_reconnect.close()
    finally:
        os.unlink(new_cert_path)
        os.unlink(new_key_path)
