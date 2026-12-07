"""
Test case name      Authorization using Contract Certificates 15118 - Online - Local contract certificate validation - Accepted
Test case Id        TC_C_50_CSMS
Use case Id(s)      C07
Requirement(s)      C07.FR.04
System under test   CSMS

Requirement Details:
    C07.FR.04: It SHALL respond with an AuthorizeResponse and SHALL include an authorization status value indicating acceptance or a reason for rejection.
        Precondition: If the CSMS receives an AuthorizeRequest.

Description         The Charging Station is able to authorize with contract certificates when it supports ISO 15118.
Purpose             To verify if the CSMS is able to validate the certificate hash data and the provided eMAID.
Prerequisite(s)     - The configured eMAID is known by the CSMS as valid.
                    - The configured contract certificate is valid.
                    - The CN of the configured contract certificate equals the configured eMAID.
                    - iso15118CertificateHashData has a responder URL that points to an OCSP service for Test System.
                    - CSMS does not have a cached OCSP response for the contract certificate.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EVConnectedPreSession

Main (Test scenario)
1. The Test System sends an AuthorizeRequest
   With idToken.idToken <Configured eMAID>
   idToken.type eMAID
   iso15118CertificateHashData contains <hashes from configured (V2G) certificate chain
2. The CSMS sends an OCSP request to responder URL of iso15118CertificateHashData to check validity
3. The Test System OCSP service reponds that certificate is valid.
4. The CSMS responds with a AuthorizeResponse
5. The Test System sends a TransactionEventRequest
   With triggerReason Authorized
6. The CSMS responds with a TransactionEventResponse
5. Execute Reusable State EnergyTransferStarted

Tool validations
* Step 2:
CSMS sends an OCSP request for iso15118CertificateHashData
* Step 3:
Test System checks that received request for iso15118CertificateHashData is valid
* Step 4: Message: AuthorizeResponse
- idTokenInfo.status Accepted
- certificateStatus Accepted
* Step 4:
Message: TransactionEventResponse
- idTokenInfo.status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the CSMS for security profile 1, the station's profile
                               (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that the station verifies the CSMS's server certificate with, at a
                               wss:// address (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    EMAID_ID_TOKEN           - <Configured eMAID>, of steps 1 and 5: the CN of the contract certificate, which the CSMS
                               knows as valid (prerequisite) (default NLTZIC00000001)
    EMAID_ID_TOKEN_TYPE      - the idToken type of steps 1 and 5, eMAID (default eMAID)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
    The configured (V2G) certificate chain is in certs/ (contract_pki.py): certs/v2g_root_ca.pem, which the CSMS trusts,
    certs/contract_sub_ca.pem and the contract certificate certs/contract_leaf.pem. The OCSP service of the Test System
    is mock_ocsp_responder.py on localhost port 19080, the responder URL of the hash data; it answers that the
    certificate is good.
"""

import asyncio
import pytest
import os

from ocpp.v201.enums import (
    AuthorizationStatusEnumType as AuthorizationStatusType,
    TriggerReasonEnumType as TriggerReasonType,
    TransactionEventEnumType as TransactionEventType,
    AuthorizeCertificateStatusEnumType,
)
from ocpp.v201.call import TransactionEvent
from ocpp.v201.datatypes import IdTokenType
from contract_pki import contract_chain_hash_data, contract_chain_with_issuers
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from reusable_states.energy_transfer_started import energy_transfer_started
from utils import get_basic_auth_headers, now_iso, validate_schema
from mock_ocsp_responder import MockOCSPResponder

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

OCSP_PORT = 19080


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_c_50(connection):
    token_id = os.environ['EMAID_ID_TOKEN']
    token_type = os.environ['EMAID_ID_TOKEN_TYPE']
    evse_id = CONFIGURED_EVSE_ID
    connector_id = CONFIGURED_CONNECTOR_ID

    # The OCSP service of the Test System: it answers that the certificate is valid ("good")
    ocsp_responder = MockOCSPResponder(port=OCSP_PORT, cert_status="good")
    ocsp_responder.start()

    try:
        assert connection.open
        cp = TziChargePoint(BASIC_AUTH_CP, connection)

        start_task = asyncio.create_task(cp.start())

        # Before: State is EVConnectedPreSession. Its CablePluggedIn event starts the transaction (TxStartPoint
        # "EVConnected,Authorized", E01.FR.02).
        transaction_id = await ev_connected_pre_session(cp, evse_id=evse_id, connector_id=connector_id)

        # iso15118CertificateHashData: the hashes of the configured certificate chain (the contract certificate and its
        # sub-CA), with the responder URL of the Test System's OCSP service
        iso15118_cert_hash_data = contract_chain_hash_data(f"http://localhost:{OCSP_PORT}/ocsp")

        # 1. The Test System sends an AuthorizeRequest with idToken.idToken <Configured eMAID>, idToken.type eMAID,
        #    iso15118CertificateHashData with the hashes of the configured certificate chain
        # 2. The CSMS sends an OCSP request to the responder URL of iso15118CertificateHashData to check validity
        # 3. The Test System OCSP service responds that the certificate is valid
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
        # Tool validation step 4 (AuthorizeResponse): idTokenInfo.status Accepted, certificateStatus Accepted
        assert auth_response.id_token_info['status'] == AuthorizationStatusType.accepted
        assert auth_response.certificate_status == AuthorizeCertificateStatusEnumType.accepted

        # 5. The Test System sends a TransactionEventRequest with triggerReason Authorized. It updates the transaction
        #    of the Before state (eventType Updated).
        # 6. The CSMS responds with a TransactionEventResponse
        event = TransactionEvent(
            event_type=TransactionEventType.updated,
            timestamp=now_iso(),
            trigger_reason=TriggerReasonType.authorized,
            seq_no=cp.next_seq_no(),
            transaction_info={
                "transaction_id": transaction_id,
                "charging_state": "EVConnected",
            },
            id_token=IdTokenType(id_token=token_id, type=token_type),
            evse={
                "id": evse_id,
                "connector_id": connector_id
            }
        )
        tx_response = await cp.send_transaction_event_request(event)

        assert tx_response is not None
        assert validate_schema(data=tx_response, schema_file_name='../schema/TransactionEventResponse.json')
        # Tool validation "Step 4" (the TransactionEventResponse of step 6): idTokenInfo.status Accepted
        assert tx_response.id_token_info is not None, "TransactionEventResponse has no idTokenInfo"
        assert tx_response.id_token_info.status == AuthorizationStatusType.accepted

        # 5. Execute Reusable State EnergyTransferStarted: the EV is connected already (EVConnectedPreSession), so only
        #    its part 2
        await energy_transfer_started(cp, evse_id=evse_id, connector_id=connector_id, transaction_id=transaction_id,
                                      ev_connected=True)

        await cp.stop_when_quiet(start_task)
    finally:
        ocsp_responder.stop()
