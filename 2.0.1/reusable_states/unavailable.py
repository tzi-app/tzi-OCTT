"""
State               Unavailable
System under test   CSMS
Description         This state will simulate that Charging Station / EVSEs / connectors are set to AvailabilityState
                    Unavailable.
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main
Manual Action: Request the CSMS to change the availability of the specified components to Inoperative.

1. The CSMS sends a ChangeAvailabilityRequest
2. The Test System responds with a ChangeAvailabilityResponse with status Accepted
3. The Test System notifies the CSMS about the current state of all connectors belonging to the specified EVSE (and
   optionally also from the EVSE itself).
    Message: StatusNotificationRequest
        - connectorStatus Unavailable
    Message: NotifyEventRequest
        - trigger Delta
        - actualValue "Unavailable"
        - component.name "ChargingStation" / EVSE / Connector
        - variable.name "AvailabilityState"
4. The CSMS responds accordingly.

Tool validations
* Step 1:
    Message ChangeAvailabilityRequest
        - operationalStatus Inoperative
        - evse <Specified evseId>
        - connectorId omitted
Post condition State is Unavailable
"""

from ocpp.v201.enums import (
    ChangeAvailabilityStatusEnumType,
    ConnectorStatusEnumType as ConnectorStatusType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from trigger import send_call


async def unavailable(cp: TziChargePoint, evse_id: int = None):
    """Sets the specified components to Unavailable: an EVSE (evse_id, the Specified evseId), or the whole Charging
    Station (no evse_id: "Charging Station set to Unavailable"). Returns the ChangeAvailabilityRequest of the CSMS
    (TziChargePoint._change_availability_data). The Test System reports the connector (<Configured connectorId>) of the
    EVSE, or of every EVSE of the station, as Unavailable.
    """
    payload = {'operationalStatus': 'Inoperative'}
    if evse_id is not None:
        payload['evse'] = {'id': evse_id}

    # Manual Action: Request the CSMS to change the availability of the specified components to Inoperative.
    # 1. The CSMS sends a ChangeAvailabilityRequest
    # 2. The Test System responds with a ChangeAvailabilityResponse with status Accepted
    cp._change_availability_response_status = ChangeAvailabilityStatusEnumType.accepted
    await cp.wait_for_request(cp._received_change_availability, send_call(cp.id, 'ChangeAvailability', payload))
    request = cp._change_availability_data

    # Tool validations step 1: operationalStatus Inoperative, evse <Specified evseId>, connectorId omitted
    assert request['operational_status'] == 'Inoperative', \
        f"Expected ChangeAvailabilityRequest.operationalStatus Inoperative, got {request['operational_status']}"
    evse = request['evse']
    if evse_id is None:
        assert evse is None, f"ChangeAvailabilityRequest.evse must be omitted for the Charging Station, got {evse}"
    else:
        assert evse is not None and evse.get('id') == evse_id, \
            f"Expected ChangeAvailabilityRequest.evse.id {evse_id}, got {evse}"
        assert evse.get('connector_id') is None, \
            f"ChangeAvailabilityRequest.evse.connectorId must be omitted, got {evse.get('connector_id')}"

    # 3. The Test System notifies the CSMS about the current state of all connectors belonging to the specified EVSE
    #    Message: StatusNotificationRequest - connectorStatus Unavailable
    #    Message: NotifyEventRequest - trigger Delta, actualValue "Unavailable", component.name Connector,
    #             variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    for evse_of_component in (range(1, CONFIGURED_NUMBER_OF_EVSES + 1) if evse_id is None else [evse_id]):
        await cp.send_connector_status(ConnectorStatusType.unavailable, evse_id=evse_of_component,
                                       connector_id=CONFIGURED_CONNECTOR_ID)
    return request
