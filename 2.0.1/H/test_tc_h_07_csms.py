"""
Test case name      Reserve a specific EVSE - Reservation Ended / not used
Test case Id        TC_H_07_CSMS
Use case Id(s)      H01(S2), H04
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         The CSMS is able to reserve a specific EVSE for a specific IdToken by sending a ReserveNowRequest
                    containing an evseId.
Purpose             To verify if the CSMS is able to handle a reservation that is canceled by the Charging Station,
                    because the EV driver did not arrive before the set expiryDateTime was reached.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific EVSE.
1. The CSMS sends a ReserveNowRequest with expiryDateTime current time + <configured transaction duration>
2. The Test System responds with a ReserveNowResponse With status Accepted
3. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE
   Message: StatusNotificationRequest with connectorStatus Reserved
   Message: NotifyEventRequest with trigger Delta actualValue "Reserved" component.name "Connector" variable.name
   "AvailabilityState"
4. The CSMS responds accordingly.
5. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE
   Message: StatusNotificationRequest with connectorStatus Available
   Message: NotifyEventRequest with trigger Delta actualValue "Available" component.name "Connector" variable.name
   "AvailabilityState"
   Note(s):
   - The Test System waits until the provided expiryDateTime from step 1 expires before executing this step.
6. The CSMS responds accordingly.
7. The Test System sends a ReservationStatusUpdateRequest With reservationUpdateStatus Expired reservationId <id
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
    TRANSACTION_DURATION     - <configured transaction duration>: how long the reservation lasts. The Manual Action asks
                               for expiryDateTime current time + this, and step 1 checks it within
                               max(10, TRANSACTION_DURATION) seconds (default 5)
"""
import asyncio
import os
import sys
from datetime import datetime, timezone, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import (
    ConnectorStatusEnumType,
    ReservationUpdateStatusEnumType,
    ReserveNowStatusEnumType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, now_iso
from trigger import send_call

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
TRANSACTION_DURATION = int(os.environ['TRANSACTION_DURATION'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_h_07(connection):
    """Reserve a specific EVSE - Reservation Ended / not used."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action: Trigger the CSMS to send a ReserveNowRequest for a specific EVSE.
    # 1. The CSMS sends a ReserveNowRequest with expiryDateTime current time + <configured transaction duration>
    # 2. The Test System responds with a ReserveNowResponse With status Accepted
    cp._reserve_now_response_status = ReserveNowStatusEnumType.accepted
    await cp.wait_for_request(cp._received_reserve_now, send_call(BASIC_AUTH_CP, "ReserveNow", {
        "id": 1,
        "expiryDateTime": now_iso(timedelta(seconds=TRANSACTION_DURATION)),
        "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
        "evseId": EVSE_ID,
    }))
    req_data = cp._reserve_now_data
    assert req_data is not None, "No ReserveNowRequest"

    # Tool validations step 1: evseId must be <Configured evseId>, connectorType must be omitted, idToken.idToken
    # <Configured valid_idtoken_idtoken>, idToken.type <Configured valid_idtoken_type>
    assert req_data['evse_id'] == EVSE_ID, \
        f"Expected ReserveNowRequest.evseId {EVSE_ID}, got {req_data['evse_id']}"
    assert req_data['connector_type'] is None, \
        f"ReserveNowRequest.connectorType must be omitted, got {req_data['connector_type']}"
    assert req_data['id_token']['id_token'] == VALID_ID_TOKEN, \
        f"Expected ReserveNowRequest.idToken.idToken {VALID_ID_TOKEN}, got {req_data['id_token']['id_token']}"
    assert req_data['id_token']['type'] == VALID_ID_TOKEN_TYPE, \
        f"Expected ReserveNowRequest.idToken.type {VALID_ID_TOKEN_TYPE}, got {req_data['id_token']['type']}"

    reservation_id = req_data['id']
    expiry_date_time = req_data['expiry_date_time']

    # Step 1: expiryDateTime current time + <configured transaction duration>
    expiry_dt = datetime.fromisoformat(expiry_date_time.replace('Z', '+00:00'))
    if expiry_dt.tzinfo is None:
        expiry_dt = expiry_dt.replace(tzinfo=timezone.utc)
    initial_wait_seconds = (expiry_dt - datetime.now(timezone.utc)).total_seconds()
    assert initial_wait_seconds > 0, \
        f"Expected expiryDateTime in the future, got delta={initial_wait_seconds:.2f}s"
    # Keep a broad tolerance because test system and CSMS clocks may drift.
    tolerance = max(10, TRANSACTION_DURATION)
    assert abs(initial_wait_seconds - TRANSACTION_DURATION) <= tolerance, \
        f"Expected expiryDateTime around now+{TRANSACTION_DURATION}s, got delta={initial_wait_seconds:.2f}s"

    # 3. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE:
    #    StatusNotificationRequest with connectorStatus Reserved, NotifyEventRequest with trigger Delta, actualValue
    #    "Reserved", component.name "Connector", variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.reserved, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # Note(s): The Test System waits until the provided expiryDateTime from step 1 expires before executing step 5.
    await asyncio.sleep(max(0.0, (expiry_dt - datetime.now(timezone.utc)).total_seconds()) + 1)

    # 5. The Test System notifies the CSMS about the current state of the connector(s) of the configured EVSE:
    #    StatusNotificationRequest with connectorStatus Available, NotifyEventRequest with trigger Delta, actualValue
    #    "Available", component.name "Connector", variable.name "AvailabilityState"
    # 6. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.available, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)

    # 7. The Test System sends a ReservationStatusUpdateRequest With reservationUpdateStatus Expired, reservationId
    #    <id received at step 1>
    # 8. The CSMS responds with a ReservationStatusUpdateResponse
    response = await cp.send_reservation_status_update(
        reservation_id=reservation_id,
        reservation_update_status=ReservationUpdateStatusEnumType.expired,
    )
    assert response is not None, "No ReservationStatusUpdateResponse"

    await cp.stop_when_quiet(start_task)
