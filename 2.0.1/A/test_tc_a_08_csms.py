"""
Test case name      TLS - Client-side certificate - Invalid certificate
Test case Id        TC_A_08_CSMS
Use case Id(s)      A00
Requirement(s)      A00.FR.405, A00.FR.407, A00.FR.409, A00.FR.410
System under test   CSMS

Requirement Details:
    A00.FR.405: The CSMS SHALL verify that the certificate belongs to this Charging Station by checking that the CN (commonName) RDN in the subject field of the certificate contains the unique serial number of the Charging Station (see Certificate Properties).
    A00.FR.407: The CSMS SHALL terminate the connection.
        Precondition: NOT A00.FR.429 AND If the Charging Station does not own a valid certificate, or if the certification path is invalid
    A00.FR.409: The CSMS SHALL act as the TLS server. (Same as A00.FR.306)
    A00.FR.410: The CSMS SHALL authenticate itself by using the CSMS certificate as server side certificate. (Same as A00.FR.307)

Description         The Charging Station uses a client-side certificate to identify itself to the CSMS, when using
                    security profile 3.
Purpose             To verify whether the CSMS is able to terminate the connection when the received client certificate
                    is invalid.
Prerequisite(s)     - The CSMS supports security profile 3
                    - This testcase can be executed multiple times, using different kinds of invalid certificates:
                    Unknown certificate
                    expired certificate
                    certificate with commonName that does not equal the serial number of the Charging Station.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System initiates a TLS handshake and sends a Client Hello to the CSMS.
2. The CSMS responds with a Server Hello
   With a server certificate
3. The Test System performs the following actions:
   Send <Configured invalid client certificate>
   Client Key Exchange
   Certificate verify
   Change Cipher Spec
   Finished
4. The CSMS deems the client certificate invalid and terminates the connection.
5. The Test System initiates a TLS handshake and sends a Client Hello to the CSMS.
6. The CSMS responds with a Server Hello
   With a server certificate
7. The Test System performs the following actions:
   Send <Configured client certificate>
   Client Key Exchange
   Certificate verify
   Change Cipher Spec
   Finished
8. The CSMS performs the following actions:
   Change Cipher Spec
   Finished
9. The Test System sends a HTTP upgrade request to the CSMS
10. The CSMS upgrades the connection to a (secured) WebSocket connection.
11. The Test System sends a BootNotificationRequest
    with reason PowerUp
    chargingStation.model <Configured model>
    chargingStation.vendorName <Configured vendorName>
12. The CSMS responds with a BootNotificationResponse
13. The Test System notifies the CSMS about the current state of all connectors.
    Message: StatusNotificationRequest
    - connectorStatus Available
    Message: NotifyEventRequest
    - trigger Delta
    - actualValue "Available"
    - component.name "Connector"
    - variable.name "AvailabilityState"
14. The CSMS responds accordingly.

Tool validations
* Step 12:
    Message: BootNotificationResponse
    with status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the BootNotificationRequest of step 11 also carries chargingStation.serialNumber, the CN
of the client certificate, which the CSMS checks on security profile 3 (B01.FR.11, B01.FR.12).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP3            - the address of the CSMS for security profile 3, the station's profile
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the server certificates of steps 2 and 6
                                  with (default certs/ca.pem)
    CP201_SP3                   - the station's identity, a station of security profile 3 (default CP202_SP3)
    TLS_INVALID_CLIENT_CERT     - <Configured invalid client certificate>, of step 3. The default is self-signed: an
                                  unknown certificate (default certs/invalid_client.pem)
    TLS_INVALID_CLIENT_KEY      - the key of TLS_INVALID_CLIENT_CERT (default certs/invalid_client.key)
    TLS_CLIENT_CERT             - <Configured client certificate>, of step 7. Its CN, the station's serial number, is
                                  the chargingStation.serialNumber of step 11 (default certs/client.pem)
    TLS_CLIENT_KEY              - the key of TLS_CLIENT_CERT (default certs/client.key)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector step 13 reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import os
import ssl
import time
import logging

import pytest
import websockets

from ocpp.v201.enums import RegistrationStatusEnumType, ConnectorStatusEnumType
from websockets.exceptions import InvalidMessage

from tzi_charge_point import TziChargePoint
from utils import create_ssl_context, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
TLS_INVALID_CLIENT_CERT = os.environ['TLS_INVALID_CLIENT_CERT']
TLS_INVALID_CLIENT_KEY = os.environ['TLS_INVALID_CLIENT_KEY']
SECURITY_PROFILE_3_CP = os.environ['CP201_SP3']


@pytest.mark.asyncio
async def test_tc_a_08():
    cp_id = SECURITY_PROFILE_3_CP
    uri = station_url(cp_id)

    # 1-3. The TLS handshake, with the <Configured invalid client certificate>
    # 4. The CSMS deems the client certificate invalid and terminates the connection. The station connects once.
    #    A00.FR.407 ("The CSMS SHALL terminate the connection") names no layer: a TLS alert, a reset, or a refused
    #    HTTP upgrade request all terminate it.
    invalid_ctx = create_ssl_context(
        ca_cert=TLS_CA_CERT,
        client_cert=TLS_INVALID_CLIENT_CERT,
        client_key=TLS_INVALID_CLIENT_KEY,
    )

    with pytest.raises((ssl.SSLError, websockets.InvalidStatusCode, ConnectionResetError, InvalidMessage)):
        await connect_station(
            uri=uri,
            attempts=1,
            subprotocols=['ocpp2.0.1'],
            ssl=invalid_ctx,
        )

    logging.info("CSMS correctly rejected invalid client certificate")

    # 5-8. The TLS handshake, with the <Configured client certificate>
    # 9. The Test System sends a HTTP upgrade request to the CSMS
    # 10. The CSMS upgrades the connection to a (secured) WebSocket connection.
    valid_ctx = create_ssl_context(
        ca_cert=TLS_CA_CERT,
        client_cert=TLS_CLIENT_CERT,
        client_key=TLS_CLIENT_KEY,
    )

    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        ssl=valid_ctx,
    )

    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 11. The Test System sends a BootNotificationRequest with reason PowerUp, the configured model and vendorName,
    #     and its serialNumber (B01.FR.11, B01.FR.12)
    # 12. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification()
    # Tool validation step 12: status Accepted
    assert boot_response.status == RegistrationStatusEnumType.accepted, \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 13. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest
    #     connectorStatus Available, NotifyEventRequest trigger Delta, actualValue "Available", component.name
    #     "Connector", variable.name "AvailabilityState"
    # 14. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.available)

    await cp.stop_when_quiet(start_task)
    await ws.close()
