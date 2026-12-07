"""
Test case name      Reserve a connector with a specific type - Success
Test case Id        TC_H_15_CSMS
Use case Id(s)      H01(S3), H03
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         The CSMS is able to reserve an EVSE with a connector with a specific type for a specific IdToken by
                    sending a ReserveNowRequest with a connectorType.
Purpose             To verify if the CSMS is able to request the Charging Station to reserve an EVSE with a connector
                    with a specific type, until the EV Driver with the specified IdToken arrives.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific ConnectorType.
1. The CSMS sends a ReserveNowRequest
2. The Test System responds with a ReserveNowResponse With status Accepted
3. The Test System notifies the CSMS about the current state of the connector
   Message: StatusNotificationRequest with connectorStatus Reserved
   Message: NotifyEventRequest with trigger Delta actualValue "Reserved" component.name "Connector" variable.name
   "AvailabilityState"
4. The CSMS responds accordingly.

Tool validations
* Step 1:
Message: ReserveNowRequest
- evseId must be omitted
- connectorType must be <Configured connectorType>
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS               - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1           - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                                 (default certs/ca.pem)
    CP201_SP1                  - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD     - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN             - <Configured valid_idtoken_idtoken>: the idToken of the reservation that the Manual
                                 Action asks for (trigger API: call/ReserveNow), which step 1 checks (default AABBCC01)
    VALID_ID_TOKEN_TYPE        - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID         - the EVSE whose connector step 3 reports Reserved (default 1)
    CONFIGURED_CONNECTOR_ID    - that connector (default 1)
    CONFIGURED_CONNECTOR_TYPE  - <Configured connectorType>: the connectorType of the reservation that the Manual Action
                                 asks for, without evseId, which step 1 checks (default cType2)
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
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
CONFIGURED_CONNECTOR_TYPE = os.environ['CONFIGURED_CONNECTOR_TYPE']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_h_15(connection):
    """Reserve a connector with a specific type - Success."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific ConnectorType.
    # 1. The CSMS sends a ReserveNowRequest
    # 2. The Test System responds with a ReserveNowResponse With status Accepted
    cp._reserve_now_response_status = ReserveNowStatusEnumType.accepted
    await cp.wait_for_request(cp._received_reserve_now, send_call(BASIC_AUTH_CP, "ReserveNow", {
        "id": 1,
        "expiryDateTime": now_iso(timedelta(seconds=60)),
        "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
        "connectorType": CONFIGURED_CONNECTOR_TYPE,
    }))
    req_data = cp._reserve_now_data
    assert req_data is not None, "No ReserveNowRequest"

    # Tool validations step 1: evseId must be omitted, connectorType must be <Configured connectorType>,
    # idToken.idToken <Configured valid_idtoken_idtoken>, idToken.type <Configured valid_idtoken_type>
    assert req_data['evse_id'] is None, f"ReserveNowRequest.evseId must be omitted, got {req_data['evse_id']}"
    assert req_data['connector_type'] == CONFIGURED_CONNECTOR_TYPE, \
        f"Expected ReserveNowRequest.connectorType {CONFIGURED_CONNECTOR_TYPE}, got {req_data['connector_type']}"
    assert req_data['id_token']['id_token'] == VALID_ID_TOKEN, \
        f"Expected ReserveNowRequest.idToken.idToken {VALID_ID_TOKEN}, got {req_data['id_token']['id_token']}"
    assert req_data['id_token']['type'] == VALID_ID_TOKEN_TYPE, \
        f"Expected ReserveNowRequest.idToken.type {VALID_ID_TOKEN_TYPE}, got {req_data['id_token']['type']}"

    # 3. The Test System notifies the CSMS about the current state of the connector: StatusNotificationRequest with
    #    connectorStatus Reserved, NotifyEventRequest with trigger Delta, actualValue "Reserved", component.name
    #    "Connector", variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.reserved, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    await cp.stop_when_quiet(start_task)
