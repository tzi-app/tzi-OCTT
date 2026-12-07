"""
State               GetInstalledCertificates
System under test   CSMS
Description         The hashData from installed certificates of the specified type will be retrieved from the
                    Charging Station
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main
Manual Action: Trigger the CSMS to send a GetInstalledCertificateIdsRequest with certificateType <Specified
               certificateType>

1. The CSMS sends a GetInstalledCertificateIdsRequest
2. The Test System responds with a GetInstalledCertificateIdsResponse With status is Accepted
   certificateHashDataChain contains an entry with following values:
   certificateHashDataChain[0].certificateType is <Specified certificateType>
   certificateHashDataChain[0].certificateHashData contains <HashData from the configured certificate of the
   specified certificateType>

Tool validations
* Step 1:
    Message: GetInstalledCertificateIdsRequest
        - certificateType must be <Specified certificateType>
Post condition Certificate of the specified certificateType is retrieved from the Charging Station.
"""

from ocpp.v201.enums import GetInstalledCertificateStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import certificate_hash_data_chain


async def get_installed_certificates(cp: TziChargePoint, certificate_type, hash_algorithm: str = 'SHA256'):
    """Returns the certificateHashDataChain that the Test System responded with (snake_case keys).

    certificate_type: the Specified certificateType (GetCertificateIdUseEnumType), or a list of several, as in TC_M_17
    ("for certificateType CSMSRootCertificate AND ManufacturerRootCertificate"): the GetInstalledCertificateIdsRequest
    then has them all (its certificateType is a list), and the response has an entry in certificateHashDataChain for
    each, in that order. hash_algorithm: the algorithm (SHA256, SHA384 or SHA512) with which the Test System hashes the
    data of the configured certificates (utils.certificate_hash_data_chain).
    """
    certificate_types = [certificate_type] if isinstance(certificate_type, str) else list(certificate_type)
    chain = [certificate_hash_data_chain(specified_type, hash_algorithm) for specified_type in certificate_types]

    # Manual Action: Trigger the CSMS to send a GetInstalledCertificateIdsRequest with certificateType <Specified
    #                certificateType>
    # 1. The CSMS sends a GetInstalledCertificateIdsRequest
    # 2. The Test System responds with a GetInstalledCertificateIdsResponse With status is Accepted, and
    #    certificateHashDataChain[0] with certificateType <Specified certificateType> and the certificateHashData of
    #    the configured certificate of that type (and an entry like it for each further Specified certificateType)
    cp._get_installed_certificate_ids_response_status = GetInstalledCertificateStatusEnumType.accepted
    cp._get_installed_certificate_ids_response_chain = chain
    await cp.wait_for_request(cp._received_get_installed_certificate_ids,
                              send_call(cp.id, 'GetInstalledCertificateIds', {'certificateType': certificate_types}))

    # Tool validation step 1: certificateType must be <Specified certificateType>: each Specified certificateType, once
    requested = cp._get_installed_certificate_ids_data['certificate_type']
    assert sorted(requested or []) == sorted(certificate_types), \
        f"Expected GetInstalledCertificateIdsRequest.certificateType {certificate_types}, got {requested}"
    return chain
