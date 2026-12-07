"""
Test case name      Install CA certificate - Failed
Test case Id        TC_M_05_CSMS
Use case Id(s)      M05
Requirement(s)      M05.FR.01, M05.FR.03
System under test   CSMS

Requirement Details:
    M05.FR.01: The Charging Station SHALL attempt to install the certificate and respond with an InstallCertificateResponse.
        Precondition: After receiving an InstallCertificateRequest
    M05.FR.03: The Charging Station SHALL indicate failure by setting status to Failed in the InstallCertificateResponse.
        Precondition: M05.FR.01 AND The installation failed

Description         The CSMS is able to request the Charging Station to install new Root CA certificates using the
                    InstallCertificateRequest message.
Purpose             To verify if the CSMS is able to handle a Charging Station reporting it failed to install the
                    requested certificate.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send an InstallCertificateRequest with certificateType CSMSRootCertificate.
1. The CSMS sends a InstallCertificateRequest
2. The Test System responds with a InstallCertificateResponse
   With status is Failed

Tool validations
* Step 1:
    Message: InstallCertificateRequest
    certificateType must be CSMSRootCertificate
    certificate contains <A certificate>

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
    The Manual Action asks the CSMS to install the configured CSMSRootCertificate, certs/ca.pem
    (utils.configured_certificate).
"""

import asyncio
import os
import time

import pytest
from cryptography import x509

from ocpp.v201.enums import InstallCertificateStatusEnumType, InstallCertificateUseEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import build_default_ssl_context, configured_certificate, connect_station, get_basic_auth_headers
from utils import station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_m_05():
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
    # Step 2: the Test System fails to install the certificate
    cp._install_certificate_response_status = InstallCertificateStatusEnumType.failed
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Trigger the CSMS to send an InstallCertificateRequest with certificateType CSMSRootCertificate.
    # 1. The CSMS sends a InstallCertificateRequest
    # 2. The Test System responds with a InstallCertificateResponse With status is Failed
    await cp.wait_for_request(cp._received_install_certificate, send_call(cp_id, 'InstallCertificate', {
        'certificateType': 'CSMSRootCertificate',
        'certificate': configured_certificate('CSMSRootCertificate'),
    }))
    request = cp._install_certificate_data

    # Tool validations step 1: certificateType must be CSMSRootCertificate
    assert request['certificate_type'] == InstallCertificateUseEnumType.csms_root_certificate, \
        f"Expected certificateType CSMSRootCertificate, got {request['certificate_type']}"
    # certificate contains <A certificate>: a PEM encoded X.509 certificate (InstallCertificateRequest.certificate)
    try:
        x509.load_pem_x509_certificate(request['certificate'].encode())
    except ValueError as error:
        pytest.fail(f"InstallCertificateRequest.certificate is not a PEM encoded X.509 certificate: {error}")

    await cp.stop_when_quiet(start_task)
    await ws.close()
