"""
Test case name      Retrieve certificates from Charging Station - CSMSRootCertificate
Test case Id        TC_M_12_CSMS
Use case Id(s)      M03
Requirement(s)      M03.FR.01
System under test   CSMS

Requirement Details:
    M03.FR.01: The Charging Station SHALL respond with a GetInstalledCertificateIdsResponse.
        Precondition: After receiving a GetInstalledCertificateIdsRequest

Description         The CSMS is able to retrieve the certificates installed at the Charging Station using the
                    GetInstalledCertificateIdsRequest message. It supports all available hash algorithms, including
                    SHA256, SHA384, and SHA512.
Purpose             To verify if the CSMS is able to retrieve the hashData from all CSMSRootCertificates stored at the
                    Charging Station, using all available hash algorithms, including SHA256, SHA384, and SHA512.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State GetInstalledCertificates for certificateType CSMSRootCertificate. The Test System responds
   with data hashed with SHA256.
2. Execute Reusable State GetInstalledCertificates for certificateType CSMSRootCertificate. The Test System responds
   with data hashed with SHA384.
3. Execute Reusable State GetInstalledCertificates for certificateType CSMSRootCertificate. The Test System responds
   with data hashed with SHA512.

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
    The configured certificate of CSMSRootCertificate is certs/ca.pem (utils.certificate_hash_data_chain).
"""

import asyncio
import os
import time

import pytest

from reusable_states.get_installed_certificates import get_installed_certificates
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_m_12():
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

    # 1. Execute Reusable State GetInstalledCertificates for certificateType CSMSRootCertificate. The Test System
    #    responds with data hashed with SHA256.
    await get_installed_certificates(cp, 'CSMSRootCertificate', 'SHA256')

    # 2. Execute Reusable State GetInstalledCertificates for certificateType CSMSRootCertificate. The Test System
    #    responds with data hashed with SHA384.
    await get_installed_certificates(cp, 'CSMSRootCertificate', 'SHA384')

    # 3. Execute Reusable State GetInstalledCertificates for certificateType CSMSRootCertificate. The Test System
    #    responds with data hashed with SHA512.
    await get_installed_certificates(cp, 'CSMSRootCertificate', 'SHA512')

    await cp.stop_when_quiet(start_task)
    await ws.close()
