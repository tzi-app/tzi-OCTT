"""
Test case name      TLS - Client-side certificate - valid certificate
Test case Id        TC_A_07_CSMS
Use case Id(s)      A00
Requirement(s)      A00.FR.409, A00.FR.410, A00.FR.415, A00.FR.416, A00.FR.421
System under test   CSMS

Requirement Details:
    A00.FR.409: The CSMS SHALL act as the TLS server. (Same as A00.FR.306)
    A00.FR.410: The CSMS SHALL authenticate itself by using the CSMS certificate as server side certificate. (Same as A00.FR.307)
    A00.FR.415: The communication channel SHALL be secured using Transport Layer Security (TLS) [4]. (Same as A00.FR.312)
    A00.FR.416: The Charging Station and CSMS SHALL only use TLS v1.2 or above. (Same as A00.FR.313)
    A00.FR.421: The CSMS SHALL support at least the following four cipher suites: TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256 TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384 TLS_RSA_WITH_AES_128_GCM_SHA256 TLS_RSA_WITH_AES_256_GCM_SHA384 (Same as A00.FR.318) Note: The CSMS will have to provide 2 different certificates to support both cipher suites. Also when using security profile 3, the CSMS should be capable of generating client side certificates for both cipher suites.

Description         The Charging Station uses a client-side certificate to identify itself to the CSMS, when using
                    security profile 3.
Purpose             To verify whether the CSMS is able to receive a client certificate provided by a Charging Station
                    and setup a secured WebSocket connection.
Prerequisite(s)     The CSMS supports security profile 3

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System terminates the connection and initiates a TLS handshake and sends a Client Hello to the CSMS.
2. The CSMS responds with a Server Hello
   With the <Configured server certificate>
3. The Test System performs the following actions:
   Send <Configured client certificate>
   Client Key Exchange
   Certificate verify
   Change Cipher Spec
   Finished
4. The CSMS performs the following actions:
   Change Cipher Spec
   Finished
5. The Test System sends a HTTP upgrade request to the CSMS
6. The CSMS upgrades the connection to a (secured) WebSocket connection.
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
* Step 8:
    Message: BootNotificationResponse
    with status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the BootNotificationRequest of step 7 also carries chargingStation.serialNumber, the CN
of the client certificate, which the CSMS checks on security profile 3 (B01.FR.11, B01.FR.12).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP3            - the address of the CSMS for security profile 3, the station's profile
                                  (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP3_RSA        - the address at which the CSMS serves its RSA server certificate for security profile
                                  3: the handshakes with the two TLS_RSA cipher suites go there
                                  (default empty: the address of the profile)
    TLS_CA_CERT                 - the CA certificate that the station verifies the <Configured server certificate> with
                                  (default certs/ca.pem)
    CP201_SP3                   - the station's identity, a station of security profile 3 (default CP202_SP3)
    TLS_CLIENT_CERT             - <Configured client certificate>, of step 3 and of the cipher suite handshakes. Its CN,
                                  the station's serial number, is the chargingStation.serialNumber of step 7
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

import pytest

from ocpp.v201.enums import RegistrationStatusEnumType, ConnectorStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import create_ssl_context, get_tls_info, connect_station
from utils import REQUIRED_TLS12_CIPHERS, cipher_suite_endpoint
from utils import station_url

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
SECURITY_PROFILE_3_CP = os.environ['CP201_SP3']

ACCEPTABLE_TLS_VERSIONS = {'TLSv1.2', 'TLSv1.3'}


async def assert_tls12_cipher_supported(security_profile):
    """A00.FR.421: the CSMS completes a TLS 1.2 handshake with each required cipher suite.

    Each suite gets a TLS handshake of its own, with the client certificate. The handshake is
    closed without an HTTP upgrade. That makes it a check of the TLS layer, as in step 3, and
    the CSMS does not see it as a connection of the station. A completed WebSocket connection
    with the station's identity would replace the connection the scenario continues on,
    because a station has one connection at a time.

    The TLS_RSA suites need the CSMS's RSA certificate (A00.FR.421 note): their handshakes go
    to CSMS_ADDRESS_SP3_RSA when the CSMS serves it at an address of its own
    (cipher_suite_endpoint).
    """
    for cipher in REQUIRED_TLS12_CIPHERS:
        host, port = cipher_suite_endpoint(security_profile, cipher)
        ssl_ctx = create_ssl_context(
            ca_cert=TLS_CA_CERT,
            client_cert=TLS_CLIENT_CERT,
            client_key=TLS_CLIENT_KEY,
        )
        ssl_ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ssl_ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ssl_ctx.set_ciphers(cipher)

        try:
            _, writer = await asyncio.open_connection(host, port, ssl=ssl_ctx, server_hostname=host)
        except Exception as exc:
            pytest.fail(f"Required TLS 1.2 cipher not supported: {cipher}, error={exc}")

        try:
            negotiated = writer.get_extra_info('ssl_object').cipher()[0]
            assert negotiated == cipher, f"Expected TLS 1.2 cipher {cipher}, negotiated {negotiated}"
            logging.info(f"TLS 1.2: cipher={negotiated}")
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError, ssl.SSLError):
                await writer.wait_closed()


@pytest.mark.asyncio
async def test_tc_a_07():
    cp_id = SECURITY_PROFILE_3_CP

    ssl_ctx = create_ssl_context(
        ca_cert=TLS_CA_CERT,
        client_cert=TLS_CLIENT_CERT,
        client_key=TLS_CLIENT_KEY,
    )

    uri = station_url(cp_id)

    # Step 3 validation, cipher suites (A00.FR.421). A handshake negotiates one suite, so
    # each required TLS 1.2 suite gets a TLS handshake of its own: steps 1-4, after which the
    # connection is terminated before any HTTP upgrade. These handshakes run before the
    # connection that goes through steps 1-10.
    await assert_tls12_cipher_supported(security_profile=3)

    # 1-4. The TLS handshake, with the <Configured client certificate>
    # 5. The Test System sends a HTTP upgrade request to the CSMS (no username/password: security profile 3)
    # 6. The CSMS upgrades the connection to a (secured) WebSocket connection.
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        ssl=ssl_ctx,
    )

    time.sleep(0.5)

    # Step 3 validation of the handshake of this connection: TLS version 1.2 or above
    tls_info = get_tls_info(ws)
    assert tls_info is not None, "TLS info should be available on a WSS connection"

    assert tls_info['tls_version'] in ACCEPTABLE_TLS_VERSIONS, \
        f"TLS version must be 1.2 or above, got {tls_info['tls_version']}"

    cipher_name, cipher_protocol, cipher_bits = tls_info['cipher']

    logging.info(f"TLS: version={tls_info['tls_version']}, cipher={cipher_name}, bits={cipher_bits}")

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 7. The Test System sends a BootNotificationRequest with reason PowerUp, the configured model and vendorName, and
    #    its serialNumber (B01.FR.11, B01.FR.12)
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
