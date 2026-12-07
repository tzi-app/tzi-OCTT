"""
Test case name      Cancel reservation of an EVSE - Success
Test case Id        TC_H_17_CSMS
Use case Id(s)      H02
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         The CSMS is able to cancel a reservation by sending a CancelReservationRequest to the Charging
                    Station.
Purpose             To verify if the CSMS is able to request the Charging Station to cancel a reservation, by sending a
                    CancelReservationRequest
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific EVSE.
1. The CSMS sends a ReserveNowRequest
2. The Test System responds with a ReserveNowResponse with status Accepted
3. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE
   Message: StatusNotificationRequest with connectorStatus Reserved
   Message: NotifyEventRequest with trigger Delta actualValue "Reserved" component.name "Connector" variable.name
   "AvailabilityState"
4. The CSMS responds accordingly.
Manual Action: Trigger the CSMS to send a CancelReservationRequest for the reservation created at step 1.
5. The CSMS sends a CancelReservationRequest
6. The Test System responds with a CancelReservationResponse With status Accepted
7. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE
   Message: StatusNotificationRequest with connectorStatus Available
   Message: NotifyEventRequest with trigger Delta actualValue "Available" component.name "Connector" variable.name
   "AvailabilityState"
8. The CSMS responds accordingly.

Tool validations
* Step 1:
Message: ReserveNowRequest
- evseId must be <Configured evseId>
- connectorType must be omitted
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>
* Step 5:
Message: CancelReservationRequest
- reservationId must be equal to the id provided at step 1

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
    VALID_ID_TOKEN           - <Configured valid_idtoken_idtoken>: the idToken of the reservation that the first Manual
                               Action asks for (trigger API: call/ReserveNow), which step 1 checks (default AABBCC01)
    VALID_ID_TOKEN_TYPE      - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the evseId of the reservation, which step 1 checks (default 1)
    CONFIGURED_CONNECTOR_ID  - the connector of the EVSE, which steps 3 and 7 report (default 1)
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import CancelReservationStatusEnumType, ConnectorStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers
from trigger import send_call
from reusable_states.reserved import reserved

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_h_17(connection):
    """Cancel reservation of an EVSE - Success."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific EVSE.
    # 1. The CSMS sends a ReserveNowRequest
    # 2. The Test System responds with a ReserveNowResponse with status Accepted
    # 3. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE:
    #    StatusNotificationRequest with connectorStatus Reserved, NotifyEventRequest with trigger Delta, actualValue
    #    "Reserved", component.name "Connector", variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    # These are the steps of the Reusable State Reserved, which also has the tool validations of step 1 (evseId
    # <Configured evseId>, connectorType omitted, idToken.idToken and idToken.type the configured valid idToken)
    reserve_now_request = await reserved(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    reservation_id = reserve_now_request['id']

    # Manual Action: Trigger the CSMS to send a CancelReservationRequest for the reservation created at step 1.
    # 5. The CSMS sends a CancelReservationRequest
    # 6. The Test System responds with a CancelReservationResponse With status Accepted
    cp._cancel_reservation_response_status = CancelReservationStatusEnumType.accepted
    await cp.wait_for_request(cp._received_cancel_reservation, send_call(BASIC_AUTH_CP, "CancelReservation", {
        "reservationId": reservation_id,
    }))

    # Tool validation step 5: reservationId must be equal to the id provided at step 1
    cancel_data = cp._cancel_reservation_data
    assert cancel_data is not None, "No CancelReservationRequest"
    assert cancel_data['reservation_id'] == reservation_id, \
        f"Expected CancelReservationRequest.reservationId {reservation_id}, got {cancel_data['reservation_id']}"

    # 7. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE:
    #    StatusNotificationRequest with connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue
    #    "Available", component.name "Connector", variable.name "AvailabilityState"
    # 8. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.available, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    await cp.stop_when_quiet(start_task)
