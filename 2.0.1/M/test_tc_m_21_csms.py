"""
Test case name      Delete a certificate from a Charging Station - Failed
Test case Id        TC_M_21_CSMS
Use case Id(s)      M04
Requirement(s)      M04.FR.01, M04.FR.07
System under test   CSMS

Requirement Details:
    M04.FR.01: The Charging Station SHALL respond with a DeleteCertificateResponse.
        Precondition: After receiving a DeleteCertificateRequest
    M04.FR.07: The CSMS SHALL use the same hashAlgorithm as the Charging Station uses to report the certificateHashData for the certificate in the GetInstalledCertificateIdsResponse.
        Precondition: When deleting a certificate

Description         The CSMS is able to request the Charging Station to delete an installed certificate using the
                    DeleteCertificateRequest message.
Purpose             To verify if CSMS is able to handle a Charging Station that fails to delete an installed
                    certificate.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     CertificateInstalled with certificateType CSMSRootCertificate.

Main (Test scenario)
Manual Action: Request the CSMS to send a DeleteCertificateRequest.
1. The CSMS sends a GetInstalledCertificateIdsRequest
2. The Test System responds with a GetInstalledCertificateIdsResponse
   With status is Accepted
   certificateHashDataChain contains an entry with following values:
   certificateHashDataChain[0].certificateType is CSMSRootCertificate
   certificateHashDataChain[0].certificateHashData.hashAlgorithm is SHA256
3. The CSMS sends a DeleteCertificateRequest
4. The Test System responds with a DeleteCertificateResponse
   With status is Failed

Tool validations
* Step 1:
    Message: GetInstalledCertificateIdsRequest
    - certificateType contains CSMSRootCertificate OR is omitted.
* Step 3:
    Message: DeleteCertificateRequest
    - certificateHashData contains <Returned certificateHashData at Step 2>.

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
    The configured certificate of CSMSRootCertificate is certs/ca.pem (utils.configured_certificate). The Manual Action
    is the trigger API's delete-certificate: the CSMS chooses the certificate to delete from what the station reports.
"""

import asyncio
import os
import time

import pytest

from ocpp.v201.enums import DeleteCertificateStatusEnumType, GetInstalledCertificateStatusEnumType

from reusable_states.certificate_installed import certificate_installed
from tzi_charge_point import TziChargePoint
from trigger import delete_certificate
from utils import build_default_ssl_context, certificate_hash_data_chain, connect_station, get_basic_auth_headers
from utils import station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])

HASH_DATA_FIELDS = {'hash_algorithm': 'hashAlgorithm', 'issuer_name_hash': 'issuerNameHash',
                    'issuer_key_hash': 'issuerKeyHash', 'serial_number': 'serialNumber'}


@pytest.mark.asyncio
async def test_tc_m_21():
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

    # Before: Reusable State CertificateInstalled with certificateType CSMSRootCertificate (with its tool validations)
    await certificate_installed(cp, 'CSMSRootCertificate')

    # Manual Action: Request the CSMS to send a DeleteCertificateRequest.
    # 1. The CSMS sends a GetInstalledCertificateIdsRequest
    # 2. The Test System responds with a GetInstalledCertificateIdsResponse With status is Accepted, and
    #    certificateHashDataChain[0]: certificateType CSMSRootCertificate, certificateHashData of the installed
    #    certificate, hashAlgorithm SHA256
    # 3. The CSMS sends a DeleteCertificateRequest
    # 4. The Test System responds with a DeleteCertificateResponse With status is Failed
    chain = [certificate_hash_data_chain('CSMSRootCertificate', 'SHA256')]
    cp._get_installed_certificate_ids_response_status = GetInstalledCertificateStatusEnumType.accepted
    cp._get_installed_certificate_ids_response_chain = chain
    cp._delete_certificate_response_status = DeleteCertificateStatusEnumType.failed
    cp._received_delete_certificate.clear()
    # The trigger API call returns once the station has answered the DeleteCertificateRequest
    await cp.wait_for_request(cp._received_get_installed_certificate_ids,
                              delete_certificate(cp_id, 'CSMSRootCertificate'))

    # Tool validation step 1: certificateType contains CSMSRootCertificate OR is omitted.
    requested = cp._get_installed_certificate_ids_data['certificate_type']
    assert requested is None or 'CSMSRootCertificate' in requested, \
        f"Expected certificateType to contain CSMSRootCertificate or to be omitted, got {requested}"

    try:
        await asyncio.wait_for(cp._received_delete_certificate.wait(), timeout=CSMS_ACTION_TIMEOUT)
    except asyncio.TimeoutError:
        pytest.fail("The CSMS sent no DeleteCertificateRequest")

    # Tool validation step 3: certificateHashData contains <Returned certificateHashData at Step 2> (M04.FR.07: the
    # same hashAlgorithm)
    returned = chain[0]['certificate_hash_data']
    deleted = cp._delete_certificate_data['certificate_hash_data']
    for field, name in HASH_DATA_FIELDS.items():
        assert deleted.get(field) == returned[field], \
            f"Expected DeleteCertificateRequest.certificateHashData.{name} {returned[field]} (returned at step 2), " \
            f"got {deleted.get(field)}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
