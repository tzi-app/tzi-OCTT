"""
Test case name      Reserve an unspecified EVSE - Amount of EVSEs available equals the amount of reservations
Test case Id        TC_H_14_CSMS
Use case Id(s)      H01(S1)
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         The CSMS is able to reserve an unspecified EVSE for a specific IdToken by sending a
                    ReserveNowRequest without an evseId.
Purpose             To verify if the CSMS is able to handle that the Charging Station sets all available EVSE to
                    reserved, when the amount of EVSEs available equals the amount of reservations.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send a ReserveNowRequest for an unspecified EVSE.
1. The CSMS sends a ReserveNowRequest
   Note(s):
   - This step needs to executed time the amount of EVSE configured for the Test System.
2. The Test System responds with a ReserveNowResponse with status Accepted
3. The Test System notifies the CSMS about the current state of all connectors
   Message: StatusNotificationRequest with connectorStatus Reserved
   Message: NotifyEventRequest with trigger Delta actualValue "Reserved" component.name "Connector" variable.name
   "AvailabilityState"
   Note(s):
   - This step will be executed after the last ReserveNowRequest has been sent from step 1.
4. The CSMS responds accordingly.

Tool validations
* Step 1:
Message: ReserveNowRequest
- evseId must be omitted
- connectorType must be omitted
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                                  (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN              - <Configured valid_idtoken_idtoken>: the idToken of the reservations that the Manual
                                  Actions ask for (trigger API: call/ReserveNow, without evseId), which step 1 checks in
                                  each ReserveNowRequest (default AABBCC01)
    VALID_ID_TOKEN_TYPE         - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE, which step 3 reports Reserved (default 1)
    CONFIGURED_NUMBER_OF_EVSES  - the amount of EVSE configured for the Test System: the number of ReserveNowRequests of
                                  step 1, with reservation ids 1 to this number (default 1)
"""
import asyncio
import os
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import ConnectorStatusEnumType, ReserveNowStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from trigger import send_call

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
CONFIGURED_NUMBER_OF_EVSES = int(os.environ['CONFIGURED_NUMBER_OF_EVSES'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_h_14(connection):
    """Reserve an unspecified EVSE - Amount of EVSEs equals reservations."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    assert CONFIGURED_NUMBER_OF_EVSES >= 1, \
        f"Expected CONFIGURED_NUMBER_OF_EVSES >= 1, got {CONFIGURED_NUMBER_OF_EVSES}"

    # Manual Action: Trigger the CSMS to send a ReserveNowRequest for an unspecified EVSE.
    # 1. The CSMS sends a ReserveNowRequest
    #    Note(s): This step needs to executed time the amount of EVSE configured for the Test System.
    # 2. The Test System responds with a ReserveNowResponse with status Accepted
    cp._reserve_now_response_status = ReserveNowStatusEnumType.accepted
    for request_index in range(CONFIGURED_NUMBER_OF_EVSES):
        await cp.wait_for_request(cp._received_reserve_now, send_call(BASIC_AUTH_CP, "ReserveNow", {
            "id": request_index + 1,
            "expiryDateTime": now_iso(timedelta(seconds=60)),
            "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
        }))
        req_data = cp._reserve_now_data
        assert req_data is not None, f"Request {request_index + 1}: no ReserveNowRequest"

        # Tool validations step 1: evseId must be omitted, connectorType must be omitted, idToken.idToken
        # <Configured valid_idtoken_idtoken>, idToken.type <Configured valid_idtoken_type>
        assert req_data['evse_id'] is None, \
            f"Request {request_index + 1}: ReserveNowRequest.evseId must be omitted, got {req_data['evse_id']}"
        assert req_data['connector_type'] is None, \
            f"Request {request_index + 1}: ReserveNowRequest.connectorType must be omitted, " \
            f"got {req_data['connector_type']}"
        assert req_data['id_token']['id_token'] == VALID_ID_TOKEN, \
            f"Request {request_index + 1}: Expected ReserveNowRequest.idToken.idToken {VALID_ID_TOKEN}, " \
            f"got {req_data['id_token']['id_token']}"
        assert req_data['id_token']['type'] == VALID_ID_TOKEN_TYPE, \
            f"Request {request_index + 1}: Expected ReserveNowRequest.idToken.type {VALID_ID_TOKEN_TYPE}, " \
            f"got {req_data['id_token']['type']}"

    # 3. The Test System notifies the CSMS about the current state of all connectors: StatusNotificationRequest with
    #    connectorStatus Reserved, NotifyEventRequest with trigger Delta, actualValue "Reserved", component.name
    #    "Connector", variable.name "AvailabilityState"
    #    Note(s): This step will be executed after the last ReserveNowRequest has been sent from step 1.
    # 4. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusEnumType.reserved)

    await cp.stop_when_quiet(start_task)
