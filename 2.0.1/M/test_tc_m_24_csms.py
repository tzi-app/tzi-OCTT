"""
Test case name      Get Charging Station Certificate status - Success
Test case Id        TC_M_24_CSMS
Use case Id(s)      M06
Requirement(s)      M06.FR.01, M06.FR.02, M06.FR.03, M06.FR.08, M06.FR.09
System under test   CSMS

Requirement Details:
    M06.FR.01: The CSMS SHALL respond with a GetCertificateStatusResponse.
        Precondition: After receiving a GetCertificateStatusRequest
    M06.FR.02: The CSMS SHALL indicate success by setting status to Accepted in the GetCertificateStatusResponse.
        Precondition: M06.FR.01 AND The CSMS was successful in retrieving the OCSP certificate status
    M06.FR.03: The CSMS SHALL include the OCSP response data in the OCSPResult field in the GetCertificateStatusResponse.
        Precondition: M06.FR.02
    M06.FR.08: The CSMS SHALL format the response data according to OCSPResponse as defined in IETF RFC 6960, formatted according to ASN.1 [X.680].
    M06.FR.09: The OCSPResponse data SHALL be DER encoded.

Description         The Charging Station is able to request the CSMS to get the status of a (V2G) Charging Station
                    certificate.
Purpose             To verify if the CSMS is able to provide the status of a requested (V2G) Charging Station
                    certificate.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends one or more subsequent GetCertificateStatusRequests
   With ocspRequestData contains <hashes from configured (V2G) certificate chain SubCA's>
2. The CSMS responds with a GetCertificateStatusResponse

Tool validations
Step 2:
    Message: GetCertificateStatusResponse
    status Accepted
    ocspResult <OCSPResponse class as defined in IETF RFC 6960. DER encoded (as defined in IETF RFC 6960), and then
    base64 encoded.>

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
    The configured (V2G) certificate chain is the Test System's own (contract_pki.py): certs/v2g_root_ca.pem and its
    sub-CA, certs/contract_sub_ca.pem. The ocspRequestData holds the hashes of the sub-CA, with the responder URL of the
    Test System's OCSP service, mock_ocsp_responder.py, at http://localhost:19080. The mock answers about the requested
    certificate, signed by the root CA. The test checks that the CSMS passes on an OCSPResponse: DER encoded, then
    base64 encoded.
"""

import asyncio
import base64
import logging
import os
import time

import pytest
from cryptography.x509 import ocsp

from ocpp.v201.enums import GetCertificateStatusEnumType

import contract_pki
from mock_ocsp_responder import MockOCSPResponder
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

OCSP_PORT = 19080


@pytest.mark.asyncio
async def test_tc_m_24():
    ocsp_responder = MockOCSPResponder(port=OCSP_PORT, cert_status="good")
    ocsp_responder.start()

    try:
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

        # 1. The Test System sends a GetCertificateStatusRequest with ocspRequestData: the hashes of the sub-CA of the
        #    configured (V2G) certificate chain
        # 2. The CSMS responds with a GetCertificateStatusResponse
        ocsp_request_data = contract_pki.ocsp_request_data(
            contract_pki.load_certificate(contract_pki.SUB_CA),
            contract_pki.load_certificate(contract_pki.ROOT_CA),
            f'http://localhost:{OCSP_PORT}',
        )
        response = await cp.send_get_certificate_status_request(ocsp_request_data)

        # Tool validation step 2: status Accepted
        assert response.status == GetCertificateStatusEnumType.accepted, \
            f"Expected GetCertificateStatusResponse status=Accepted, got {response.status}"

        # Tool validation step 2: ocspResult is an OCSPResponse (RFC 6960), DER encoded, then base64 encoded
        assert response.ocsp_result is not None and len(response.ocsp_result) > 0, \
            "ocspResult must be present in GetCertificateStatusResponse"
        try:
            ocsp_response = ocsp.load_der_ocsp_response(base64.b64decode(response.ocsp_result, validate=True))
        except ValueError as exc:
            pytest.fail(f"ocspResult is not a base64 encoded DER OCSPResponse: {exc}")
        logging.info(f"ocspResult: OCSPResponse with responseStatus {ocsp_response.response_status.name}")

        await cp.stop_when_quiet(start_task)
        await ws.close()
    finally:
        ocsp_responder.stop()
