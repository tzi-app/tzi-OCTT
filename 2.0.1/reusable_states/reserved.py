"""
State               Reserved
System under test   CSMS
Description         This state will simulate a reservation for a specified evse.
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main
Manual Action: Trigger the CSMS to send a ReserveNowRequest for specific EVSE.

1. The CSMS sends a ReserveNowRequest
2. The Test System responds with a ReserveNowResponse With status Accepted
3. The Test System notifies the CSMS about the current state of the connector(s) of the Specified EVSE
    Message: StatusNotificationRequest
        with connectorStatus Reserved
    Message: NotifyEventRequest
        with trigger Delta
        actualValue "Reserved"
        component.name "Connector"
        variable.name "AvailabilityState"
4. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message: ReserveNowRequest
        - evseId must be <Specified evseId>
        - connectorType must be omitted
        - idToken.idToken <Configured valid_idtoken_idtoken>
        - idToken.type <Configured valid_idtoken_type>
Post condition State is Reserved
"""

import os
from datetime import timedelta

from ocpp.v201.enums import (
    ConnectorStatusEnumType as ConnectorStatusType,
    ReserveNowStatusEnumType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from trigger import send_call
from utils import now_iso

VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']

# How long the reservation that the Manual Action asks for is valid, in seconds
RESERVATION_DURATION = 300


async def reserved(cp: TziChargePoint, evse_id: int = CONFIGURED_EVSE_ID, connector_id: int = CONFIGURED_CONNECTOR_ID,
                   reservation_id: int = 1):
    """Returns the ReserveNowRequest of the CSMS (TziChargePoint._reserve_now_data).

    evse_id: the Specified evseId. connector_id: the connector of that EVSE (<Configured connectorId>).
    reservation_id: the id of the reservation that the Manual Action asks for.
    """
    # Manual Action: Trigger the CSMS to send a ReserveNowRequest for specific EVSE.
    # 1. The CSMS sends a ReserveNowRequest
    # 2. The Test System responds with a ReserveNowResponse With status Accepted
    cp._reserve_now_response_status = ReserveNowStatusEnumType.accepted
    await cp.wait_for_request(cp._received_reserve_now, send_call(cp.id, 'ReserveNow', {
        'id': reservation_id,
        'expiryDateTime': now_iso(timedelta(seconds=RESERVATION_DURATION)),
        'idToken': {'idToken': VALID_ID_TOKEN, 'type': VALID_ID_TOKEN_TYPE},
        'evseId': evse_id,
    }))
    request = cp._reserve_now_data

    # Tool validations step 1
    assert request['evse_id'] == evse_id, f"Expected ReserveNowRequest.evseId {evse_id}, got {request['evse_id']}"
    assert request['connector_type'] is None, \
        f"ReserveNowRequest.connectorType must be omitted, got {request['connector_type']}"
    assert request['id_token']['id_token'] == VALID_ID_TOKEN, \
        f"Expected ReserveNowRequest.idToken.idToken {VALID_ID_TOKEN}, got {request['id_token']['id_token']}"
    assert request['id_token']['type'] == VALID_ID_TOKEN_TYPE, \
        f"Expected ReserveNowRequest.idToken.type {VALID_ID_TOKEN_TYPE}, got {request['id_token']['type']}"

    # 3. The Test System notifies the CSMS about the current state of the connector(s) of the Specified EVSE
    #    Message: StatusNotificationRequest with connectorStatus Reserved
    #    Message: NotifyEventRequest with trigger Delta, actualValue "Reserved", component.name "Connector",
    #             variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusType.reserved, evse_id=evse_id, connector_id=connector_id)
    return request
