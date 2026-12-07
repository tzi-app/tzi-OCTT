"""
Test case name      Authorization using Contract Certificates 15118 - Online - Local contract certificate validation - Rejected
Test case Id        TC_C_51_CSMS
Use case Id(s)      C07
Requirement(s)      C07.FR.16
System under test   CSMS

Requirement Details:
    C07.FR.16: CSMS SHALL return an AuthorizationResponse containing a certificateStatus = CertificateRevoked and an idTokenInfo.status = Invalid
        Precondition: C07.FR.04 AND the certificate chain (provided in certificate or iso15118CertificateHashData) has been revoked

Description         The Charging Station is able to authorize with contract certificates when it supports ISO 15118.
Purpose             To verify if the CSMS is able to validate the certificate hash data and the provided eMAID.
Prerequisite(s)     - The configured eMAID is known by the CSMS as valid.
                    - The contract certificate is revoked.
                    - iso15118CertificateHashData has a responder URL that points to an OCSP service for Test System.
                    - CSMS does not have a cached OCSP response for the contract certificate.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EVConnectedPreSession

Main (Test scenario)
1. The Test System sends an AuthorizeRequest
   With idToken.idToken <Configured valid_idtoken_idtoken>
   idToken.type <Configured valid_idtoken_type>
   iso15118CertificateHashData contains <hashes from configured (V2G) certificate chain
2. The CSMS sends an OCSP request to responder URL of iso15118CertificateHashData to check validity
3. The Test System OCSP service responds that certificate is revoked.
4. The CSMS responds with a AuthorizeResponse

Tool validations
* Step 2:
CSMS sends an OCSP request for iso15118CertificateHashData
* Step 3:
Test System checks that received request for iso15118CertificateHashData is valid
* Step 4: Message: AuthorizeResponse
- idTokenInfo.status Invalid
- certificateStatus CertificateRevoked

Post scenario validations:
N/a

--- Not part of the official test case ---

Errata 2026-09: 6.3.2 (2026-06) corrected step 3: the OCSP service responds that the certificate is revoked (it said
valid). It removed the post scenario validations, as not applicable to the CSMS ("EV is not authorized and shall not
charge: Charging Station does not send TransactionEventRequest with: - triggerReason = Authorized or chargingState =
Charging").
Following the specification: step 1 sends the configured eMAID (idToken.type eMAID), not <Configured
valid_idtoken_idtoken>: the AuthorizeRequest SHALL contain the eMAID (C07.FR.02), and the prerequisite names the
configured eMAID.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the CSMS for security profile 1, the station's profile
                               (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that the station verifies the CSMS's server certificate with, at a
                               wss:// address (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    EMAID_ID_TOKEN           - the configured eMAID, of step 1, following the specification (not <Configured
                               valid_idtoken_idtoken>): the CN of the contract certificate, which the CSMS knows as
                               valid (prerequisite) (default NLTZIC00000001)
    EMAID_ID_TOKEN_TYPE      - the idToken type of step 1, eMAID (default eMAID)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of EVConnectedPreSession (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of EVConnectedPreSession (default 1)
    The configured (V2G) certificate chain is in certs/ (contract_pki.py): certs/v2g_root_ca.pem, which the CSMS trusts,
    certs/contract_sub_ca.pem and the contract certificate certs/contract_leaf.pem. The OCSP service of the Test System
    is mock_ocsp_responder.py on localhost port 19081, the responder URL of the hash data; it answers that the contract
    certificate is revoked (its sub-CA stays good).
"""

import asyncio
import pytest
import os

from ocpp.v201.enums import (
    AuthorizationStatusEnumType as AuthorizationStatusType,
    AuthorizeCertificateStatusEnumType,
)
import contract_pki
from contract_pki import contract_chain_hash_data, contract_chain_with_issuers
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from utils import get_basic_auth_headers, validate_schema
from mock_ocsp_responder import MockOCSPResponder

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

OCSP_PORT = 19081


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_c_51(connection):
    token_id = os.environ['EMAID_ID_TOKEN']
    token_type = os.environ['EMAID_ID_TOKEN_TYPE']
    evse_id = CONFIGURED_EVSE_ID
    connector_id = CONFIGURED_CONNECTOR_ID

    # The OCSP service of the Test System: it answers that the contract certificate is revoked
    contract_certificate = contract_pki.load_certificate(contract_pki.CONTRACT)
    ocsp_responder = MockOCSPResponder(port=OCSP_PORT, revoked_serials={contract_certificate.serial_number})
    ocsp_responder.start()

    try:
        assert connection.open
        cp = TziChargePoint(BASIC_AUTH_CP, connection)

        start_task = asyncio.create_task(cp.start())

        # Before: State is EVConnectedPreSession
        await ev_connected_pre_session(cp, evse_id=evse_id, connector_id=connector_id)

        # iso15118CertificateHashData: the hashes of the configured certificate chain (the contract certificate and its
        # sub-CA), with the responder URL of the Test System's OCSP service
        iso15118_cert_hash_data = contract_chain_hash_data(f"http://localhost:{OCSP_PORT}/ocsp")

        # 1. The Test System sends an AuthorizeRequest with iso15118CertificateHashData with the hashes of the
        #    configured certificate chain. Following the specification, its idToken is the configured eMAID, not
        #    <Configured valid_idtoken_idtoken>: the AuthorizeRequest SHALL contain the eMAID (C07.FR.02).
        # 2. The CSMS sends an OCSP request to the responder URL of iso15118CertificateHashData to check validity
        # 3. The Test System OCSP service responds that the certificate is revoked (errata 2026-09)
        # 4. The CSMS responds with an AuthorizeResponse
        auth_response = await cp.send_authorization_request_with_iso15118(
            id_token=token_id,
            token_type=token_type,
            iso15118_certificate_hash_data=iso15118_cert_hash_data,
        )

        # Tool validation step 2: the CSMS sends an OCSP request for iso15118CertificateHashData
        assert ocsp_responder.requests_received > 0, "CSMS did not send an OCSP request to the mock responder"
        # Tool validation step 3: the Test System checks that the received request for iso15118CertificateHashData is
        # valid: an OCSP request (RFC 6960) that the Test System's OCSP service could read, about certificates of the
        # hash data, among them the contract certificate. A malformed or empty request is not valid.
        assert not ocsp_responder.malformed_requests, \
            f"CSMS sent {len(ocsp_responder.malformed_requests)} request(s) to the OCSP responder that are not RFC " \
            f"6960 OCSP requests with a CertID: " \
            f"{[(method, received[:40]) for method, received in ocsp_responder.malformed_requests]}"
        chain_with_issuers = contract_chain_with_issuers()
        for request in ocsp_responder.requests:
            assert any(request.is_about(certificate, issuer) for certificate, issuer in chain_with_issuers), \
                f"OCSP request about a certificate that is not in the hash data (serial {request.serial_number:X})"
        contract, sub_ca = chain_with_issuers[0]
        assert any(request.is_about(contract, sub_ca) for request in ocsp_responder.requests), \
            "CSMS did not ask about the contract certificate"

        assert auth_response is not None
        assert validate_schema(data=auth_response, schema_file_name='../schema/AuthorizeResponse.json')
        # Tool validation step 4: idTokenInfo.status Invalid, certificateStatus CertificateRevoked
        assert auth_response.id_token_info['status'] == AuthorizationStatusType.invalid
        assert auth_response.certificate_status == AuthorizeCertificateStatusEnumType.certificate_revoked

        await cp.stop_when_quiet(start_task)
    finally:
        ocsp_responder.stop()
