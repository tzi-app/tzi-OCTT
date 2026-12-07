"""
Test case name      Install CA certificate - ManufacturerRootCertificate
Test case Id        TC_M_02_CSMS
Use case Id(s)      M05
Requirement(s)      M05.FR.01
System under test   CSMS

Requirement Details:
    M05.FR.01: The Charging Station SHALL attempt to install the certificate and respond with an InstallCertificateResponse.
        Precondition: After receiving an InstallCertificateRequest

Description         The CSMS is able to request the Charging Station to install new Root CA certificates using the
                    InstallCertificateRequest message.
Purpose             To verify if the CSMS is able to request a Charging Station to install a new
                    ManufacturerRootCertificate.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State CertificateInstalled for certificateType ManufacturerRootCertificate

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                              (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    The configured certificate of ManufacturerRootCertificate is made for the test run (utils.configured_certificate).
"""

import asyncio
import os
import time

import pytest

from reusable_states.certificate_installed import certificate_installed
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_m_02():
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD),
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State CertificateInstalled for certificateType ManufacturerRootCertificate
    #    (with the state's tool validations)
    await certificate_installed(cp, 'ManufacturerRootCertificate')

    await cp.stop_when_quiet(start_task)
    await ws.close()
