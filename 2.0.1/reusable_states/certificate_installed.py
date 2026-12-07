"""
State               CertificateInstalled
System under test   CSMS
Description         A pre configured certificate of the specified certificateType will be installed.
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main
Manual Action: Trigger the CSMS to send an InstallCertificateRequest with certificateType <Specified certificateType>

1. The CSMS sends a InstallCertificateRequest
2. The Test System responds with a InstallCertificateResponse With status is Accepted

Tool validations
* Step 1:
    Message: InstallCertificateRequest
        - certificateType must be <Specified certificateType>
        - certificate must be <The configured certificate of the specified certificateType.>
Post condition Certificate of the specified certificateType is stored at the Charging Station.
"""

from ocpp.v201.enums import InstallCertificateStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import configured_certificate, same_certificate


async def certificate_installed(cp: TziChargePoint, certificate_type: str):
    """Returns the InstallCertificateRequest of the CSMS (TziChargePoint._install_certificate_data).

    certificate_type: the Specified certificateType (InstallCertificateUseEnumType). The configured certificate of that
    type is utils.configured_certificate(certificate_type).
    """
    certificate = configured_certificate(certificate_type)

    # Manual Action: Trigger the CSMS to send an InstallCertificateRequest with certificateType <Specified
    #                certificateType>
    # 1. The CSMS sends a InstallCertificateRequest
    # 2. The Test System responds with a InstallCertificateResponse With status is Accepted
    cp._install_certificate_response_status = InstallCertificateStatusEnumType.accepted
    await cp.wait_for_request(cp._received_install_certificate, send_call(cp.id, 'InstallCertificate', {
        'certificateType': certificate_type,
        'certificate': certificate,
    }))
    request = cp._install_certificate_data

    # Tool validations step 1
    assert request['certificate_type'] == certificate_type, \
        f"Expected InstallCertificateRequest.certificateType {certificate_type}, got {request['certificate_type']}"
    assert same_certificate(request['certificate'], certificate), \
        f"InstallCertificateRequest.certificate is not the configured certificate of {certificate_type}: " \
        f"{request['certificate']}"
    return request
