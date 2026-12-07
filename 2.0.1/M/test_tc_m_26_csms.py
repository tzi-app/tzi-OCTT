"""
Test case name      Certificate Installation EV - Success
Test case Id        TC_M_26_CSMS
Use case Id(s)      M01
Requirement(s)      M01.FR.01
System under test   CSMS

Requirement Details:
    M01.FR.01: The Charging Station SHALL forward the request to the CSMS using the Get15118EVCertificateRequest message with action = Install.
        Precondition: Upon receiving an ISO 15118 CertificateInstallationReq

Description         The EV initiates installing a new certificate. The Charging Station forwards the request for a new
                    certificate to the CSMS.
Purpose             To verify if the CSMS is able to return the Raw CertificateInstallationRes response for the EV to
                    the Charging Station.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a Get15118EVCertificateRequest
   With action Install
   iso15118SchemaVersion urn:iso:15118:2:2013:MsgDef
2. The CSMS responds with a Get15118EVCertificateResponse

Tool validations
* Step 2:
    Message: Get15118EVCertificateResponse
    - status Accepted
    - exiResponse <Raw CertificateInstallationRes response for the EV, Base64 encoded.>

Post scenario validations:
N/a

--- Not part of the official test case ---

Errata 2026-09: step 1 also carries iso15118SchemaVersion urn:iso:15118:2:2013:MsgDef (errata 6.3.3, one table for
TC_M_26 and TC_M_28). That table gives step 1 action Update as well: for TC_M_26 this contradicts its own step 1 and
M01.FR.01 (the Charging Station forwards a CertificateInstallationReq with action = Install), so the test keeps action
Install.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                              (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    The exiRequest is the EV's sample CertificateInstallationReq in certs/ev_certificate_requests.json
    (utils.ev_certificate_request). The CSMS passes it on to a certificate provisioning service; the Test System's
    mock_cps_proxy.py answers at http://localhost:19081. The test checks that exiResponse is base64 encoded; it does not
    decode the EXI content.
"""

import asyncio
import base64
import binascii
import logging
import os
import time

import pytest

from ocpp.v201.enums import CertificateActionEnumType, Iso15118EVCertificateStatusEnumType

from mock_cps_proxy import MockCpsProxy
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, ev_certificate_request, get_basic_auth_headers
from utils import station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

CPS_PROXY_PORT = 19081


@pytest.mark.asyncio
async def test_tc_m_26():
    cps_proxy = MockCpsProxy(port=CPS_PROXY_PORT)
    cps_proxy.start()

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

        # 1. The Test System sends a Get15118EVCertificateRequest with action Install and iso15118SchemaVersion
        #    urn:iso:15118:2:2013:MsgDef (errata 2026-09), and the EV's CertificateInstallationReq as exiRequest
        # 2. The CSMS responds with a Get15118EVCertificateResponse
        response = await cp.send_get_15118_ev_certificate_request(
            iso15118_schema_version='urn:iso:15118:2:2013:MsgDef',
            action=CertificateActionEnumType.install,
            exi_request=ev_certificate_request('CertificateInstallationReq'),
        )

        # Tool validation step 2: status Accepted
        assert response.status == Iso15118EVCertificateStatusEnumType.accepted, \
            f"Expected Get15118EVCertificateResponse status=Accepted, got {response.status}"

        # Tool validation step 2: exiResponse <Raw CertificateInstallationRes response for the EV, Base64 encoded.>
        assert response.exi_response, "exiResponse must be present in Get15118EVCertificateResponse"
        try:
            base64.b64decode(response.exi_response, validate=True)
        except (binascii.Error, ValueError) as error:
            pytest.fail(f"exiResponse is not base64 encoded: {error}")

        await cp.stop_when_quiet(start_task)
        await ws.close()
    finally:
        cps_proxy.stop()
