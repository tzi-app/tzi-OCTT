"""
Test case name      Charging Station cancels reservation when Faulted
Test case Id        TC_H_20_CSMS
Use case Id(s)      H01
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         The Charging Station will cancel reservations, when the EVSE specified for a reservation is set to
                    an inoperative state.
Purpose             To verify if the CSMS is able to handle it when the reservation is canceled when the availability
                    state of the EVSE specified for the reservation is set to Faulted by the Test System.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific EVSE.
1. The CSMS sends a ReserveNowRequest
2. The Test System responds with a ReserveNowResponse With status Accepted
3. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE
   Message: StatusNotificationRequest with connectorStatus Reserved
   Message: NotifyEventRequest with trigger Delta actualValue "Reserved" component.name "Connector" variable.name
   "AvailabilityState"
4. The CSMS responds accordingly.
5. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE
   Message: StatusNotificationRequest with connectorStatus Faulted
   Message: NotifyEventRequest with trigger Delta actualValue "Faulted" component.name "Connector" variable.name
   "AvailabilityState"
6. The CSMS responds accordingly.
7. The Test System sends a ReservationStatusUpdateRequest With reservationUpdateStatus Removed reservationId <id
   received at step 1>
8. The CSMS responds with a ReservationStatusUpdateResponse

Tool validations
* Step 1:
Message: ReserveNowRequest
- evseId must be <Configured evseId>
- connectorType must be omitted
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of the reservation that the Manual Action
                               asks for (trigger API: call/ReserveNow), which step 1 checks (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the evseId of the reservation, which step 1 checks (default 1)
    CONFIGURED_CONNECTOR_ID  - the connector of the EVSE, which steps 3 and 5 report (default 1)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import ConnectorStatusEnumType, ReservationUpdateStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers
from reusable_states.reserved import reserved

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_h_20(connection):
    """Charging Station cancels reservation when Faulted."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific EVSE.
    # 1. The CSMS sends a ReserveNowRequest
    # 2. The Test System responds with a ReserveNowResponse With status Accepted
    # 3. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE:
    #    StatusNotificationRequest with connectorStatus Reserved, NotifyEventRequest with trigger Delta, actualValue
    #    "Reserved", component.name "Connector", variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    # These are the steps of the Reusable State Reserved, which also has the tool validations of step 1 (evseId
    # <Configured evseId>, connectorType omitted, idToken.idToken and idToken.type the configured valid idToken)
    reserve_now_request = await reserved(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    reservation_id = reserve_now_request['id']

    # 5. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE:
    #    StatusNotificationRequest with connectorStatus Faulted, NotifyEventRequest with trigger Delta, actualValue
    #    "Faulted", component.name "Connector", variable.name "AvailabilityState"
    # 6. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.faulted, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # 7. The Test System sends a ReservationStatusUpdateRequest With reservationUpdateStatus Removed, reservationId
    #    <id received at step 1>
    # 8. The CSMS responds with a ReservationStatusUpdateResponse
    response = await cp.send_reservation_status_update(
        reservation_id=reservation_id,
        reservation_update_status=ReservationUpdateStatusEnumType.removed,
    )
    assert response is not None, "No ReservationStatusUpdateResponse"

    await cp.stop_when_quiet(start_task)
