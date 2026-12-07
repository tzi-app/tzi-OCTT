"""
Test case name      Retrieve certificates from Charging Station - V2GCertificateChain
Test case Id        TC_M_15_CSMS
Use case Id(s)      M03
Requirement(s)      M03.FR.01, M03.FR.05
System under test   CSMS

Requirement Details:
    M03.FR.01: The Charging Station SHALL respond with a GetInstalledCertificateIdsResponse.
        Precondition: After receiving a GetInstalledCertificateIdsRequest
    M03.FR.05: The Charging Station SHALL include the hash data for each installed certificate belonging to a V2G certificate chain. Sub CA certificates SHALL be placed as a childCertificate under the V2G Charging Station certificate.
        Precondition: When the Charging Station receives a GetInstalledCertificateIdsRequest with certificateType V2GCertificateChain

Description         The CSMS is able to retrieve the certificates installed at the Charging Station using the
                    GetInstalledCertificateIdsRequest message.
Purpose             To verify if the CSMS is able to retrieve the hashData from all certificates that are part of a
                    V2GCertificateChain stored at the Charging Station.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State GetInstalledCertificates for certificateType V2GCertificateChain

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
    The configured certificate of V2GCertificateChain is certs/contract_leaf.pem, issued by certs/contract_sub_ca.pem,
    whose hashData is the childCertificateHashData (M03.FR.05, utils.certificate_hash_data_chain).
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
async def test_tc_m_15():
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

    # 1. Execute Reusable State GetInstalledCertificates for certificateType V2GCertificateChain
    #    (with the state's tool validations; the Test System answers with the hashData of the configured certificate)
    await get_installed_certificates(cp, 'V2GCertificateChain')

    await cp.stop_when_quiet(start_task)
    await ws.close()
