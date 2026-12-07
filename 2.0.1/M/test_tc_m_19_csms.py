"""
Test case name      Retrieve certificates from Charging Station - No matching certificate found
Test case Id        TC_M_19_CSMS
Use case Id(s)      M03
Requirement(s)      M03.FR.01, M03.FR.02
System under test   CSMS

Requirement Details:
    M03.FR.01: The Charging Station SHALL respond with a GetInstalledCertificateIdsResponse.
        Precondition: After receiving a GetInstalledCertificateIdsRequest
    M03.FR.02: The Charging Station SHALL indicate this by setting status in the GetInstalledCertificateIdsResponse to NotFound.
        Precondition: M03.FR.01 AND No certificate matching certificateType was found

Description         The CSMS is able to retrieve the certificates installed at the Charging Station using the
                    GetInstalledCertificateIdsRequest message.
Purpose             To verify if the CSMS is able to handle a response from the Charging Station indicating it was not
                    able to find a certificate for the requested criteria.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send a GetInstalledCertificateIdsRequest with certificateType
ManufacturerRootCertificate.
1. The CSMS sends a GetInstalledCertificateIdsRequest
2. The Test System responds with a GetInstalledCertificateIdsResponse
   With status is NotFound
   certificateHashDataChain is omitted.

Tool validations
* Step 1:
    Message: GetInstalledCertificateIdsRequest
    - certificateType is ManufacturerRootCertificate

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
"""

import asyncio
import os
import time

import pytest

from ocpp.v201.enums import GetInstalledCertificateStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_m_19():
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

    # Manual Action: Trigger the CSMS to send a GetInstalledCertificateIdsRequest with certificateType
    #                ManufacturerRootCertificate.
    # 1. The CSMS sends a GetInstalledCertificateIdsRequest
    # 2. The Test System responds with a GetInstalledCertificateIdsResponse With status is NotFound,
    #    certificateHashDataChain omitted
    cp._get_installed_certificate_ids_response_status = GetInstalledCertificateStatusEnumType.notFound
    cp._get_installed_certificate_ids_response_chain = None
    await cp.wait_for_request(cp._received_get_installed_certificate_ids,
                              send_call(cp_id, 'GetInstalledCertificateIds',
                                        {'certificateType': ['ManufacturerRootCertificate']}))

    # Tool validation step 1: certificateType is ManufacturerRootCertificate
    requested = cp._get_installed_certificate_ids_data['certificate_type']
    assert requested == ['ManufacturerRootCertificate'], \
        f"Expected certificateType [ManufacturerRootCertificate], got {requested}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
