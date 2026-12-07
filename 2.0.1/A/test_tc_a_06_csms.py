"""
Test case name      TLS - server-side certificate - TLS version too low
Test case Id        TC_A_06_CSMS
Use case Id(s)      A00
Requirement(s)      A00.FR.314, A00.FR.315, A00.FR.409, A00.FR.416, A00.FR.417, A00.FR.418
System under test   CSMS

Requirement Details:
    A00.FR.314: Both of these endpoints SHALL check the version of TLS used.
    A00.FR.315: The CSMS SHALL terminate the connection.
        Precondition: A00.FR.314 AND The CSMS detects that the Charging Station only allows connections using an older version of TLS, or only allows SSL
    A00.FR.409: The CSMS SHALL act as the TLS server. (Same as A00.FR.306)
    A00.FR.416: The Charging Station and CSMS SHALL only use TLS v1.2 or above. (Same as A00.FR.313)
    A00.FR.417: Both of these endpoints SHALL check the version of TLS used. (Same as A00.FR.314)
    A00.FR.418: The CSMS SHALL terminate the connection. (Same as A00.FR.315)
        Precondition: A00.FR.417 AND The CSMS detects that the Charging Station only allows connections using an older version of TLS, or only allows SSL

Description         The CSMS uses a server-side certificate to identify itself to the Charging Station, when using
                    security profile 2 or 3.
Purpose             To verify whether the CSMS is able to terminate the connection when it notices the used TLS version
                    is lower than 1.2.
Prerequisite(s)     The CSMS supports security profile 2 and/or 3

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System terminates the connection and initiates a TLS handshake with a TLS version lower than 1.2 and
   sends a Client Hello to the CSMS.
2. The CSMS notices that the TLS version is lower than 1.2 and terminates the connection.
3. The Test System initiates a TLS handshake with TLS version 1.2 or higher and sends a Client Hello to the CSMS.
4. The CSMS responds with a Server Hello
   With the <Configured server certificate>
5. The Test System performs the following actions:
   Send client certificate
   Client Key Exchange
   Certificate verify
   Change Cipher Spec
   Finished
6. The CSMS performs the following actions:
   Change Cipher Spec
   Finished
Note(s):
- The client certificate is only sent when the CSMS uses security profile 3.
7. The Test System sends a HTTP upgrade request to the CSMS
8. The CSMS upgrades the connection to a (secured) WebSocket connection.
Note(s):
- The HTTP request only contains a username/password combination when the CSMS uses security profile 2.
9. The Test System sends a BootNotificationRequest
   with reason PowerUp
   chargingStation.model <Configured model>
   chargingStation.vendorName <Configured vendorName>
10. The CSMS responds with a BootNotificationResponse
11. The Test System notifies the CSMS about the current state of all connectors.
    Message: StatusNotificationRequest
    - connectorStatus Available
    Message: NotifyEventRequest
    - trigger Delta
    - actualValue "Available"
    - component.name "Connector"
    - variable.name "AvailabilityState"
12. The CSMS responds accordingly.

Tool validations
* Step 10:
    Message: BootNotificationResponse
    - status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: on security profile 3 the BootNotificationRequest of step 9 also carries
chargingStation.serialNumber, the CN of the client certificate, which the CSMS checks (B01.FR.11, B01.FR.12).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP2            - the address of the CSMS for security profile 2, where the station of security profile
                                  2 connects (steps 1 and 3) (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP3            - the address of the CSMS for security profile 3, where the station of security profile
                                  3 connects (steps 1 and 3) (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the <Configured server certificate> of
                                  step 4 with (default certs/ca.pem)
    CP201_SP2                   - the station of security profile 2 (default CP202_SP2)
    BASIC_AUTH_CP_PASSWORD      - the Basic Auth password of security profile 2, in the HTTP upgrade request of step 7
                                  (default test1234test1234)
    CP201_SP3                   - the station of security profile 3 (default CP202_SP3)
    TLS_CLIENT_CERT             - the client certificate of security profile 3, sent in step 5. Its CN, the station's
                                  serial number, is the chargingStation.serialNumber of step 9 on security profile 3
                                  (default certs/client.pem)
    TLS_CLIENT_KEY              - the key of TLS_CLIENT_CERT (default certs/client.key)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 11 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import os
import ssl
import time
import logging

import pytest

from ocpp.v201.enums import RegistrationStatusEnumType, ConnectorStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, create_ssl_context, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
SECURITY_PROFILE_2_CP = os.environ['CP201_SP2']
SECURITY_PROFILE_3_CP = os.environ['CP201_SP3']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("security_profile", [2, 3])
async def test_tc_a_06(security_profile):
    if security_profile == 2:
        cp_id = SECURITY_PROFILE_2_CP
        headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)
    else:
        cp_id = SECURITY_PROFILE_3_CP
        headers = {}

    uri = station_url(cp_id)

    # 1. The Test System initiates a TLS handshake with a TLS version lower than 1.2 and sends a Client Hello.
    #    The client has to be able to offer such a version. Python sets TLS 1.2 as the minimum version, and OpenSSL 3
    #    disables TLS 1.0 and 1.1 above security level 0. Without the two settings below, the handshake fails in the
    #    client, before a Client Hello reaches the CSMS.
    low_tls_ctx = create_ssl_context(
        ca_cert=TLS_CA_CERT,
        client_cert=TLS_CLIENT_CERT if security_profile == 3 else None,
        client_key=TLS_CLIENT_KEY if security_profile == 3 else None,
        max_tls_version=ssl.TLSVersion.TLSv1_1,
        check_hostname=False,
    )
    low_tls_ctx.minimum_version = ssl.TLSVersion.TLSv1
    low_tls_ctx.set_ciphers('DEFAULT:@SECLEVEL=0')

    # 2. The CSMS notices that the TLS version is lower than 1.2 and terminates the connection. The station connects
    #    once.
    with pytest.raises((ssl.SSLError, ConnectionError)) as terminated:
        await connect_station(
            uri=uri,
            attempts=1,
            subprotocols=['ocpp2.0.1'],
            extra_headers=headers,
            ssl=low_tls_ctx,
        )

    # Check that the CSMS terminated the connection, and that the client did not give up before
    # sending its Client Hello.
    assert getattr(terminated.value, 'reason', None) != 'NO_PROTOCOLS_AVAILABLE', \
        f"The client could not offer a TLS version lower than 1.2: {terminated.value}"
    logging.info(f"CSMS terminated the TLS < 1.2 handshake: {terminated.value}")

    # 3-6. The TLS handshake with TLS 1.2 or higher, with the client certificate on security profile 3
    # 7. The Test System sends a HTTP upgrade request, with a username/password combination on security profile 2
    # 8. The CSMS upgrades the connection to a (secured) WebSocket connection.
    ssl_ctx = create_ssl_context(
        ca_cert=TLS_CA_CERT,
        client_cert=TLS_CLIENT_CERT if security_profile == 3 else None,
        client_key=TLS_CLIENT_KEY if security_profile == 3 else None,
    )

    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )

    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 9. The Test System sends a BootNotificationRequest with reason PowerUp, the configured model and vendorName
    #    (and, on security profile 3, its serialNumber: B01.FR.11, B01.FR.12)
    # 10. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification()
    # Tool validation step 10: status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 11. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest
    #     connectorStatus Available, NotifyEventRequest trigger Delta, actualValue "Available", component.name
    #     "Connector", variable.name "AvailabilityState"
    # 12. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
    await ws.close()
