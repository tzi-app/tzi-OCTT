"""
State               Booted
System under test   CSMS
Description         This state will simulate that the Charging Station is completely power cycled. The Test System end
                    in a state where it is "booted" back up and is in idle mode.
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main

1. The Test System sends a BootNotificationRequest with reason PowerUp chargingStation.model <Configured model>
   chargingStation.vendorName <Configured vendorName>
2. The CSMS responds with a BootNotificationResponse
3. The Test System notifies the CSMS about the current state of all connectors.
    Message: StatusNotificationRequest
        with connectorStatus Available
    Message: NotifyEventRequest
        with trigger Delta
        actualValue "Available"
        component.name "Connector"
        variable.name "AvailabilityState"
4. The CSMS responds accordingly.

Tool validations
* Step 2: Message: BootNotificationResponse - status Accepted
Post condition State is Booted
"""

from ocpp.v201.enums import ConnectorStatusEnumType as ConnectorStatusType

from tzi_charge_point import TziChargePoint


async def booted(cp: TziChargePoint, reason: str = None):
    """Returns the BootNotificationResponse.

    reason: the reason of the BootNotificationRequest. By default PowerUp, the reason of the state, unless the station
    reboots because of a ResetRequest of the CSMS that it accepted: then RemoteReset, as the station SHALL indicate the
    reason of its boot (B01.FR.09; TziChargePoint.send_boot_notification).
    """
    # 1. The Test System sends a BootNotificationRequest with reason PowerUp, chargingStation.model <Configured model>
    #    and chargingStation.vendorName <Configured vendorName>
    # 2. The CSMS responds with a BootNotificationResponse
    boot_response = await cp.send_boot_notification(reason=reason)
    assert boot_response is not None, "No BootNotificationResponse"
    # Tool validation step 2: status Accepted
    assert boot_response.status == 'Accepted', \
        f"Expected BootNotificationResponse.status Accepted, got {boot_response.status}"

    # 3. The Test System notifies the CSMS about the current state of all connectors.
    #    Message: StatusNotificationRequest with connectorStatus Available
    #    Message: NotifyEventRequest with trigger Delta, actualValue "Available", component.name "Connector",
    #             variable.name "AvailabilityState"
    # 4. The CSMS responds accordingly.
    await cp.send_all_connectors_status(ConnectorStatusType.available)
    return boot_response
