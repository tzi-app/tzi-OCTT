"""
State               ISO15118SmartCharging
System under test   CSMS
Description
Before
    Configuration State:    N/a
    Memory State:           N/a
    Reusable State(s):      N/a

Main

1. The Test System sends a NotifyEVChargingNeedsRequest with evseId <Configured evseId>
   maxScheduleTuples & chargingNeeds <Configured values from mock EV>
2. The CSMS responds with a NotifyEVChargingNeedsResponse.
3. The CSMS sends a SetChargingProfileRequest
   Note(s):
       - If NotifyEVChargingNeedsResponseStatus was Processing, the Test System will wait 60 seconds for the request
4. The Test System responds with a SetChargingProfileResponse with: status Accepted
5. The Test System sends a NotifyEVChargingScheduleRequest with evseId <COnfigured evseId>
   chargingSchedule <ChargingSchedule provided at step 3>
6. The CSMS responds with a NotifyEVChargingScheduleResponse.
7. The Test System sends a TransactionEventRequest with triggerReason <ChargingStateChanged>
   transactionInfo.chargingState <Charging>
8. The CSMS responds with a TransactionEventResponse.

Tool validations
* Step 2:
    Message: NotifyEVChargingNeedsResponse
        - Status must be Accepted or Processing
* Step 3:
    Message: SetChargingProfileRequest
        - chargingProfilePurpose must be <TxProfile>
        - transactionId must be <Provided transactionId from before>
* Step 4:
    Message: NotifyEVChargingScheduleResponse
        - status must be <Accepted>
"""

import asyncio
import os

from ocpp.v201 import call
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingProfileStatusEnumType,
    ChargingStateEnumType as ChargingStateType,
    EnergyTransferModeEnumType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import now_iso

CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])

# <Configured values from mock EV>: the charging needs of the EV, with AC charging parameters, which a
# NotifyEVChargingNeedsRequest SHALL contain (K17.FR.06), and the number of schedule tuples it can take
MOCK_EV_CHARGING_NEEDS = {
    'requested_energy_transfer': EnergyTransferModeEnumType.ac_three_phase,
    'ac_charging_parameters': {
        'energy_amount': 50000,
        'ev_min_current': 6,
        'ev_max_current': 32,
        'ev_max_voltage': 230,
    },
}
MOCK_EV_MAX_SCHEDULE_TUPLES = 10

# "If NotifyEVChargingNeedsResponseStatus was Processing, the Test System will wait 60 seconds for the request"
PROCESSING_WAIT = 60


async def iso15118_smart_charging(cp: TziChargePoint, transaction_id: str, evse_id: int = CONFIGURED_EVSE_ID,
                                  connector_id: int = CONFIGURED_CONNECTOR_ID):
    """Returns the SetChargingProfileRequest of step 3 (TziChargePoint._set_charging_profile_data: evse_id and
    charging_profile).

    transaction_id: the transaction of the states before (Authorized, EVConnectedPreSession): "<Provided transactionId
    from before>". The station answers the SetChargingProfileRequest with the handler of TziChargePoint
    (on_set_charging_profile), or with one of a subclass that sets _set_charging_profile_data and signals
    _received_set_charging_profile likewise.
    """
    cp._set_charging_profile_response_status = ChargingProfileStatusEnumType.accepted
    cp._received_set_charging_profile.clear()

    # 1. The Test System sends a NotifyEVChargingNeedsRequest with evseId <Configured evseId>, maxScheduleTuples &
    #    chargingNeeds <Configured values from mock EV>
    # 2. The CSMS responds with a NotifyEVChargingNeedsResponse.
    needs_response = await cp.call(call.NotifyEVChargingNeeds(
        charging_needs=MOCK_EV_CHARGING_NEEDS,
        evse_id=evse_id,
        max_schedule_tuples=MOCK_EV_MAX_SCHEDULE_TUPLES,
    ))
    assert needs_response is not None, "No NotifyEVChargingNeedsResponse"
    # Tool validation step 2: Status must be Accepted or Processing
    assert needs_response.status in ('Accepted', 'Processing'), \
        f"Expected NotifyEVChargingNeedsResponse.status Accepted or Processing, got {needs_response.status}"

    # 3. The CSMS sends a SetChargingProfileRequest. If NotifyEVChargingNeedsResponseStatus was Processing, the Test
    #    System will wait 60 seconds for the request.
    # 4. The Test System responds with a SetChargingProfileResponse with: status Accepted
    timeout = max(CSMS_ACTION_TIMEOUT, PROCESSING_WAIT) if needs_response.status == 'Processing' \
        else CSMS_ACTION_TIMEOUT
    try:
        await asyncio.wait_for(cp._received_set_charging_profile.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        raise AssertionError(f"The CSMS sent no SetChargingProfileRequest within {timeout} s") from None
    request = cp._set_charging_profile_data
    profile = request['charging_profile']
    # Tool validations step 3: chargingProfilePurpose must be TxProfile, transactionId the provided transactionId
    assert profile.get('charging_profile_purpose') == 'TxProfile', \
        f"Expected chargingProfile.chargingProfilePurpose TxProfile, got {profile.get('charging_profile_purpose')}"
    assert profile.get('transaction_id') == transaction_id, \
        f"Expected chargingProfile.transactionId {transaction_id}, got {profile.get('transaction_id')}"

    # 5. The Test System sends a NotifyEVChargingScheduleRequest with evseId <Configured evseId>, chargingSchedule
    #    <ChargingSchedule provided at step 3>
    # 6. The CSMS responds with a NotifyEVChargingScheduleResponse.
    schedule_response = await cp.call(call.NotifyEVChargingSchedule(
        time_base=now_iso(),
        charging_schedule=profile['charging_schedule'][0],
        evse_id=evse_id,
    ))
    assert schedule_response is not None, "No NotifyEVChargingScheduleResponse"
    # Tool validation "step 4" (the response of step 6): status must be Accepted
    assert schedule_response.status == 'Accepted', \
        f"Expected NotifyEVChargingScheduleResponse.status Accepted, got {schedule_response.status}"

    # 7. The Test System sends a TransactionEventRequest with triggerReason <ChargingStateChanged>,
    #    transactionInfo.chargingState <Charging>
    # 8. The CSMS responds with a TransactionEventResponse.
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateType.charging},
        evse={'id': evse_id, 'connector_id': connector_id},
    ))
    assert response is not None, "No TransactionEventResponse"
    return request
