"""
Test case name      TLS - server-side certificate - Valid certificate
Test case Id        TC_A_04_CSMS
Use case Id(s)      A00
Requirement(s)      A00.FR.306, A00.FR.307, A00.FR.312, A00.FR.318, A00.FR.321, A00.FR.502, A00.FR.503, A00.FR.507,
                    A00.FR.508, A00.FR.510
System under test   CSMS

Requirement Details:
    A00.FR.306: The CSMS SHALL act as the TLS server.
    A00.FR.307: The CSMS SHALL authenticate itself by using the CSMS certificate as server side certificate.
    A00.FR.312: The communication channel SHALL be secured using Transport Layer Security (TLS) [4].
    A00.FR.318: The CSMS SHALL support at least the following four cipher suites: TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256 TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384 TLS_RSA_WITH_AES_128_GCM_SHA256 TLS_RSA_WITH_AES_256_GCM_SHA384 Note: The CSMS will have to provide 2 different certificates to support both cipher suites. Also when using security profile 3, the CSMS should be capable of generating client side certificates for both cipher suites.
    A00.FR.321: The TLS Server and Client SHALL NOT use TLS compression methods to avoid compression side-channel attacks and to ensure interoperability as described in Section 6 of [10].
    A00.FR.502: This translates into a key that SHALL be at least 2048 bits long.
        Precondition: A00.FR.501 AND RSA or DSA
    A00.FR.503: This translates into a key that SHALL be at least 224 bits long.
        Precondition: A00.FR.501 AND elliptic curve cryptography
    A00.FR.507: The certificates SHALL be stored and transmitted in the X.509 format encoded in Privacy-Enhanced Mail (PEM) format.
    A00.FR.508: All certificates SHALL include a serial number.
    A00.FR.510: For the CSMS certificate, the subject field SHALL match the FQDN of the endpoint of the server in the CN (commonName) RDN.

Description         The CSMS uses a server-side certificate to identify itself to the Charging Station, when using
                    security profile 2 or 3.
Purpose             To verify whether the CSMS is able to provide a valid server certificate and setup a secured
                    WebSocket connection.
Prerequisite(s)     The CSMS supports security profile 2 and/or 3

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System terminates the connection and initiates a TLS handshake and sends a Client Hello to the CSMS.
2. The CSMS responds with a Server Hello
   With the <Configured server certificate>
3. The Test System performs the following actions:
   Send client certificate
   Client Key Exchange
   Certificate verify
   Change Cipher Spec
   Finished
4. The CSMS performs the following actions:
   Change Cipher Spec
   Finished
Note(s):
- The client certificate is only sent when the CSMS uses security profile 3.
5. The Test System sends a HTTP upgrade request to the CSMS
6. The CSMS upgrades the connection to a (secured) WebSocket connection.
Note(s):
- The HTTP request only contains a username/password combination when the CSMS uses security profile 2.
7. The Test System sends a BootNotificationRequest
   with reason PowerUp
   chargingStation.model <Configured model>
   chargingStation.vendorName <Configured vendorName>
8. The CSMS responds with a BootNotificationResponse
9. The Test System notifies the CSMS about the current state of all connectors.
   Message: StatusNotificationRequest
   - connectorStatus Available
   Message: NotifyEventRequest
   - trigger Delta
   - actualValue "Available"
   - component.name "Connector"
   - variable.name "AvailabilityState"
10. The CSMS responds accordingly.

Tool validations
* Step 3:
    The Test System validates the following before finishing the TLS handshake:
    - The CSMS must use TLS version 1.2 or above
    At least the following set of cipher suites must be supported:
    TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256
    AND
    TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384
    AND
    TLS_RSA_WITH_AES_128_GCM_SHA256
    AND
    TLS_RSA_WITH_AES_256_GCM_SHA384
    - When using RSA or DSA the key must be at least 2048 bits long.
    and when using elliptic curve cryptography the key must be at least 224 bits long.
    - The received server side certificate must be transmitted in the X.509 format encoded in Privacy-Enhanced Mail
      (PEM) format.
    - The certificate must include a serial number.
    - The subject field of the certificate must contain a commonName RDN which consists of the FQDN of the endpoint
      of the server.
    NOTE: If one of the above validations fails, the Test System can still proceed with the next steps of the testcase
    (if it is able to), but the testcase will FAIL and the Test System reports why it failed.
* Step 8:
    Message: BootNotificationResponse
    with status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: on security profile 3 the BootNotificationRequest of step 7 also carries
chargingStation.serialNumber, the CN of the client certificate, which the CSMS checks (B01.FR.11, B01.FR.12).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP2            - the address of the CSMS for security profile 2, where the station of security profile
                                  2 connects (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP3            - the address of the CSMS for security profile 3, where the station of security profile
                                  3 connects (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP2_RSA        - the address at which the CSMS serves its RSA server certificate for security profile
                                  2: the handshakes with the two TLS_RSA cipher suites go there
                                  (default empty: the address of the profile)
    CSMS_ADDRESS_SP3_RSA        - the address at which the CSMS serves its RSA server certificate for security profile
                                  3: the handshakes with the two TLS_RSA cipher suites go there
                                  (default empty: the address of the profile)
    TLS_CA_CERT                 - the CA certificate that the station verifies the <Configured server certificate> with
                                  (default certs/ca.pem)
    CP201_SP2                   - the station of security profile 2 (default CP202_SP2)
    BASIC_AUTH_CP_PASSWORD      - the Basic Auth password of security profile 2, in the HTTP upgrade request of step 5
                                  (default test1234test1234)
    CP201_SP3                   - the station of security profile 3 (default CP202_SP3)
    TLS_CLIENT_CERT             - the client certificate of security profile 3, sent in step 3. Its CN, the station's
                                  serial number, is the chargingStation.serialNumber of step 7 on security profile 3
                                  (default certs/client.pem)
    TLS_CLIENT_KEY              - the key of TLS_CLIENT_CERT (default certs/client.key)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 9 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import contextlib
import os
import time
import logging
import ssl
from urllib.parse import urlparse

import pytest

from ocpp.v201.enums import RegistrationStatusEnumType, ConnectorStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, create_ssl_context, get_tls_info, validate_cert_key_size
from utils import validate_cert_x509_pem, connect_station
from utils import REQUIRED_TLS12_CIPHERS, cipher_suite_endpoint
from utils import station_url

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
SECURITY_PROFILE_2_CP = os.environ['CP201_SP2']
SECURITY_PROFILE_3_CP = os.environ['CP201_SP3']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

ACCEPTABLE_TLS_VERSIONS = {'TLSv1.2', 'TLSv1.3'}


def validate_server_certificate(peer_cert, peer_cert_der, server_host):
    """Step 3 checks on a certificate the CSMS served in a TLS handshake.

    A00.FR.508 (serial number), A00.FR.510 (the CN is the FQDN of the endpoint), A00.FR.502
    and A00.FR.503 (key size), A00.FR.507 (X.509, PEM). Returns (commonName, serialNumber,
    key size).
    """
    assert peer_cert, "Peer certificate must be present"

    subject = dict(x[0] for x in peer_cert.get('subject', ()))
    assert 'commonName' in subject, "Certificate subject must contain commonName"
    assert peer_cert.get('serialNumber'), "Certificate must include a serial number"
    assert subject.get('commonName') == server_host, \
        f"Certificate commonName must match endpoint FQDN ({server_host}), got {subject.get('commonName')}"

    # Public key size: RSA/DSA >= 2048, ECC >= 224
    key_size = validate_cert_key_size(peer_cert_der)

    validate_cert_x509_pem(peer_cert_der)

    return subject.get('commonName'), peer_cert.get('serialNumber'), key_size


async def assert_tls12_cipher_supported(security_profile):
    """A00.FR.318: the CSMS completes a TLS 1.2 handshake with each required cipher suite.

    Each suite gets a TLS handshake of its own, which is closed without an HTTP upgrade. That
    makes it a check of the TLS layer, as in step 3, and the CSMS does not see it as a
    connection of the station. A completed WebSocket connection with the station's identity
    would replace the connection the scenario continues on, because a station has one
    connection at a time.

    The certificate served for each suite is validated like the one in step 3. The
    ECDHE_ECDSA suites are served the CSMS's EC certificate, and the TLS_RSA suites its RSA
    certificate (A00.FR.318 note): at CSMS_ADDRESS_SP2_RSA or CSMS_ADDRESS_SP3_RSA when the
    CSMS serves it at an address of its own (cipher_suite_endpoint).
    """
    for cipher in REQUIRED_TLS12_CIPHERS:
        host, port = cipher_suite_endpoint(security_profile, cipher)
        ssl_ctx = create_ssl_context(
            ca_cert=TLS_CA_CERT,
            client_cert=TLS_CLIENT_CERT if security_profile == 3 else None,
            client_key=TLS_CLIENT_KEY if security_profile == 3 else None,
        )
        ssl_ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ssl_ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ssl_ctx.set_ciphers(cipher)

        try:
            _, writer = await asyncio.open_connection(host, port, ssl=ssl_ctx, server_hostname=host)
        except Exception as exc:
            pytest.fail(f"Required TLS 1.2 cipher not supported: {cipher}, error={exc}")

        try:
            ssl_obj = writer.get_extra_info('ssl_object')
            negotiated = ssl_obj.cipher()[0]
            assert negotiated == cipher, f"Expected TLS 1.2 cipher {cipher}, negotiated {negotiated}"

            common_name, serial, key_size = validate_server_certificate(
                ssl_obj.getpeercert(), ssl_obj.getpeercert(binary_form=True), host)
            logging.info(f"TLS 1.2: cipher={negotiated}, key_size={key_size}, "
                         f"CN={common_name}, serial={serial}")
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError, ssl.SSLError):
                await writer.wait_closed()


@pytest.mark.asyncio
@pytest.mark.parametrize("security_profile", [2, 3])
async def test_tc_a_04(security_profile):
    if security_profile == 2:
        cp_id = SECURITY_PROFILE_2_CP
        ssl_ctx = create_ssl_context(ca_cert=TLS_CA_CERT)
        headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)
    else:
        cp_id = SECURITY_PROFILE_3_CP
        ssl_ctx = create_ssl_context(
            ca_cert=TLS_CA_CERT,
            client_cert=TLS_CLIENT_CERT,
            client_key=TLS_CLIENT_KEY,
        )
        headers = {}

    uri = station_url(cp_id)
    server_host = urlparse(uri).hostname

    # Step 3 validation, cipher suites (A00.FR.318). A handshake negotiates one suite, so
    # each required TLS 1.2 suite gets a TLS handshake of its own: steps 1-4 with the step 3
    # validations, after which the connection is terminated before any HTTP upgrade. These
    # handshakes run before the connection that goes through steps 1-10.
    await assert_tls12_cipher_supported(security_profile=security_profile)

    # 1-4. The TLS handshake, with the client certificate on security profile 3
    # 5. The Test System sends a HTTP upgrade request, with a username/password combination on security profile 2
    # 6. The CSMS upgrades the connection to a (secured) WebSocket connection.
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )

    time.sleep(0.5)

    # Step 3 validations of the handshake of this connection
    tls_info = get_tls_info(ws)
    assert tls_info is not None, "TLS info should be available on a WSS connection"

    # TLS version must be 1.2 or above
    assert tls_info['tls_version'] in ACCEPTABLE_TLS_VERSIONS, \
        f"TLS version must be 1.2 or above, got {tls_info['tls_version']}"

    cipher_name, cipher_protocol, cipher_bits = tls_info['cipher']

    # Server certificate: serial number, commonName, key size, X.509 PEM
    common_name, serial, key_size = validate_server_certificate(
        tls_info['peer_cert'], tls_info['peer_cert_der'], server_host)

    logging.info(f"TLS: version={tls_info['tls_version']}, cipher={cipher_name}, "
                 f"bits={cipher_bits}, key_size={key_size}, CN={common_name}, "
                 f"serial={serial}")

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 7. The Test System sends a BootNotificationRequest with reason PowerUp, the configured model and vendorName
    #    (and, on security profile 3, its serialNumber: B01.FR.11, B01.FR.12)
    # 8. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification()
    # Tool validation step 8: status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 9. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest
    #    connectorStatus Available, NotifyEventRequest trigger Delta, actualValue "Available", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 10. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
    await ws.close()
