"""
Test case name      Update Charging Station Certificate by request of CSMS - Success - Charging Station Certificate
Test case Id        TC_A_11_CSMS
Use case Id(s)      A02 & F06
Requirement(s)      A02.FR.11, A02.FR.14, F06.FR.01
System under test   CSMS

Requirement Details:
    A02.FR.11: The CSMS SHALL set status to Accepted in the SignCertificateResponse.
        Precondition: Upon receipt of a SignCertificateRequest AND It is able to process the request
    A02.FR.14: It is RECOMMENDED for the CSMS to set the certificateType field in the CertificateSignedRequest to the type of certificate in the SignCertificateRequest.
        Precondition: When receiving a SignCertificateRequest with certificateType included
    F06.FR.01: In the TriggerMessageRequest message, the CSMS SHALL indicate which message(s) it wishes to receive.

Description         The CSMS is able to request the Charging Station to update its charging station certificate using
                    the TriggerMessageRequest message.
Purpose             To verify if the CSMS is able to request the Charging Station to update its Charging Station
                    Certificate.
Prerequisite(s)     The CSMS supports security profile 3

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State RenewChargingStationCertificate
2. The Test System disconnects its current connection and reconnects to the CSMS with the new certificate.
3. The CSMS accepts the incoming connection request using the new certificate.

Tool validations
N/a

Post scenario validations:
The Test System and the CSMS are connected.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                        - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP3                    - the address of the CSMS for security profile 3, the station's profile
                                          (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                         - the CA certificate that the station verifies the CSMS's server certificate
                                          with. It is also the configured CSMS Root certificate, which signs the renewed
                                          certificate (RenewChargingStationCertificate, step 5) (default certs/ca.pem)
    CP201_SP3                           - the station's identity, a station of security profile 3 (default CP202_SP3)
    TLS_CLIENT_CERT                     - the client certificate before the renewal. Its CN, the station's serial
                                          number, is the CN of the CSR (RenewChargingStationCertificate, step 3)
                                          (default certs/client.pem)
    TLS_CLIENT_KEY                      - the key of TLS_CLIENT_CERT (default certs/client.key)
    CONFIGURED_CSR_COUNTRY              - the country (C) of the subject of the CSR (default NL)
    CONFIGURED_CSR_ORGANIZATION         - the organization (O) of the subject of the CSR (default TZI Test)
    CONFIGURED_CSR_ORGANIZATIONAL_UNIT  - the organizational unit (OU) of the subject of the CSR (default OCTT)
"""

import asyncio
import os
import time
import logging

import pytest

from reusable_states.renew_charging_station_certificate import renew_charging_station_certificate
from tzi_charge_point import TziChargePoint
from utils import create_ssl_context, save_private_key_to_temp, save_cert_chain_to_temp, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
SECURITY_PROFILE_3_CP = os.environ['CP201_SP3']


@pytest.mark.asyncio
async def test_tc_a_11():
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
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State RenewChargingStationCertificate (with its tool validations)
    certificate_chain, private_key = await renew_charging_station_certificate(cp)
    logging.info(f"Received signed certificate chain (length={len(certificate_chain)})")

    # 2. The Test System disconnects its current connection and reconnects to the CSMS with the new certificate.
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
        # 3. The CSMS accepts the incoming connection request using the new certificate.
        ws_reconnect = await connect_station(
            uri=uri,
            subprotocols=['ocpp2.0.1'],
            ssl=new_ssl_ctx,
        )
        # Post scenario validation: the Test System and the CSMS are connected.
        assert ws_reconnect.open, "CSMS must accept connection after charging station certificate renewal"
        await ws_reconnect.close()
    finally:
        os.unlink(new_cert_path)
        os.unlink(new_key_path)
