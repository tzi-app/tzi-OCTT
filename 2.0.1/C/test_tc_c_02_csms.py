"""
Test case name      Local start transaction - Authorization Invalid/Unknown
Test case Id        TC_C_02_CSMS
Use case Id(s)      C01, C04, C06
Requirement(s)      C01.FR.07 OR C04.FR.01 OR C06.FR.04
System under test   CSMS

Requirement Details:
    C01.FR.07: AuthorizeResponse SHALL include an authorization status value indicating acceptance or a reason for rejection.
    C04.FR.01: The CSMS SHALL respond with an AuthorizeResponse message with status = Invalid.
        Precondition: When the CSMS receives an AuthorizeRequest with a keyCode that is not valid at this Charging Station
    C06.FR.04: it SHALL respond with an AuthorizeResponse and SHALL include an authorization status value indicating acceptance or a reason for rejection.
        Precondition: If the CSMS receives an AuthorizeRequest.

Description         When a Charging Station needs to charge an EV, it needs to authorize the EV Driver first at the CSMS
                    before the charging can be started or stopped.
Purpose             To verify whether the CSMS is able to report that an idToken is NOT valid.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends an AuthorizeRequest with idToken.idToken <Configured invalid_idtoken_idtoken>
   idToken.type <Configured invalid_idtoken_type>
2. The CSMS responds with an AuthorizeResponse

Tool validations
* Step 2:
Message: AuthorizeResponse
- idTokenInfo.status Invalid or Unknown

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    INVALID_ID_TOKEN        - <Configured invalid_idtoken_idtoken>: Invalid at the CSMS, or unknown to it
                              (default AABBCC02)
    INVALID_ID_TOKEN_TYPE   - <Configured invalid_idtoken_type> (default ISO14443)
"""

import asyncio
import pytest
import os

from ocpp.v201.enums import AuthorizationStatusEnumType as AuthorizationStatusType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, validate_schema

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_c_02(connection):
    token_id = os.environ['INVALID_ID_TOKEN']
    token_type = os.environ['INVALID_ID_TOKEN_TYPE']

    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)

    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends an AuthorizeRequest with idToken.idToken <Configured invalid_idtoken_idtoken>,
    #    idToken.type <Configured invalid_idtoken_type>
    # 2. The CSMS responds with an AuthorizeResponse
    authorization_response = await cp.send_authorization_request(id_token=token_id, token_type=token_type,
                                                                 skip_schema_validation=True)

    assert authorization_response is not None
    assert validate_schema(data=authorization_response, schema_file_name='../schema/AuthorizeResponse.json')

    # Tool validation step 2: idTokenInfo.status Invalid or Unknown
    assert authorization_response.id_token_info['status'] in [AuthorizationStatusType.invalid,
                                                              AuthorizationStatusType.unknown]

    await cp.stop_when_quiet(start_task)
