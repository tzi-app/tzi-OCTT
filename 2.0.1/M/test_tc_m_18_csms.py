"""
Test case name      Retrieve certificates from Charging Station - All certificateTypes
Test case Id        TC_M_18_CSMS
Use case Id(s)      M03
Requirement(s)      M03.FR.01
System under test   CSMS

Requirement Details:
    M03.FR.01: The Charging Station SHALL respond with a GetInstalledCertificateIdsResponse.
        Precondition: After receiving a GetInstalledCertificateIdsRequest

Description         The CSMS is able to retrieve the certificates installed at the Charging Station using the
                    GetInstalledCertificateIdsRequest message.
Purpose             To verify if the CSMS is able to retrieve the hashData from all Root CA and V2GCertificateChain
                    certificates stored at the Charging Station.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send a GetInstalledCertificateIdsRequest without certificateType.
1. The CSMS sends a GetInstalledCertificateIdsRequest
2. The Test System responds with a GetInstalledCertificateIdsResponse
   With status is Accepted
   certificateHashDataChain contains <The hashData of all certificates stored at the Test System truststore>

Tool validations
* Step 1:
    Message: GetInstalledCertificateIdsRequest
    - certificateType is omitted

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
    The Test System truststore: the configured certificate of each certificateType (utils.certificate_hash_data_chain):
    CSMSRootCertificate, ManufacturerRootCertificate, V2GRootCertificate, MORootCertificate and V2GCertificateChain.
"""

import asyncio
import os
import time

import pytest

from ocpp.v201.enums import GetInstalledCertificateStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import build_default_ssl_context, certificate_hash_data_chain, connect_station, get_basic_auth_headers
from utils import station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# The certificates stored at the Test System truststore: a root certificate of each type, and a V2G certificate chain
TRUSTSTORE = ['CSMSRootCertificate', 'ManufacturerRootCertificate', 'V2GRootCertificate', 'MORootCertificate',
              'V2GCertificateChain']


@pytest.mark.asyncio
async def test_tc_m_18():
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

    # Manual Action: Trigger the CSMS to send a GetInstalledCertificateIdsRequest without certificateType.
    # 1. The CSMS sends a GetInstalledCertificateIdsRequest
    # 2. The Test System responds with a GetInstalledCertificateIdsResponse With status is Accepted, and
    #    certificateHashDataChain with the hashData of all certificates stored at the Test System truststore
    cp._get_installed_certificate_ids_response_status = GetInstalledCertificateStatusEnumType.accepted
    cp._get_installed_certificate_ids_response_chain = [certificate_hash_data_chain(certificate_type)
                                                        for certificate_type in TRUSTSTORE]
    await cp.wait_for_request(cp._received_get_installed_certificate_ids,
                              send_call(cp_id, 'GetInstalledCertificateIds', {}))

    # Tool validation step 1: certificateType is omitted
    requested = cp._get_installed_certificate_ids_data['certificate_type']
    assert requested is None, f"Expected certificateType to be omitted, got {requested}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
