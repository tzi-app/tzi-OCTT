"""
Test case name      Charging with load leveling based on High Level Communication - EV charging profile exceeds limits
Test case Id        TC_K_55_CSMS
Use case Id(s)      K15,K16,K17
Requirement(s)      K15.FR.12,K15.FR.13,K16.FR.07,K16.FR.08,K17.FR.12,K17.FR.13
System under test   CSMS

Requirement Details:
    K15.FR.12: CSMS responds with NotifyEVChargingScheduleResponse with status Rejected to Charging Station.
        Precondition: K15.FR.10 AND EV charging profile is NOT within limits of CSMS ChargingSchedule
    K15.FR.13: CSMS starts new renegotiation as per use case K16.
        Precondition: K15.FR.12
    K16.FR.07: CSMS responds with NotifyEVChargingScheduleResponse with status Rejected to Charging Station.
        Precondition: K16.FR.05 AND EV charging profile is NOT within limits of CSMS ChargingSchedule
    K16.FR.08: CSMS starts new renegotiation as per use case K16.
        Precondition: K16.FR.07
    K17.FR.12: CSMS responds with NotifyEVChargingScheduleResponse with status Rejected to Charging Station.
        Precondition: K17.FR.10 AND EV charging profile is NOT within limits of CSMS ChargingSchedule
    K17.FR.13: CSMS starts new renegotiation as per use case K16.
        Precondition: K17.FR.12

Description         ISO15118-1 E1 AC Charging with load leveling based on High Level Communication, and E4 DC charging
                    with load leveling based on High Level Communication.
Purpose             To verify if the CSMS is able to renegotiate when it receives the EV charging schedule which
                    exceeds the profile limits.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is Authorized
                       State is EVConnectedPreSession

Main (Test scenario)
1. The Test System sends a NotifyEVChargingNeedsRequest.
   With evseId <Configured evseId>
   maxScheduleTuples & chargingNeeds <Configured values from mock EV>
2. The CSMS responds with a NotifyEVChargingNeedsResponse.
3. The CSMS sends a SetChargingProfileRequest
4. The Test System responds with a SetChargingProfileResponse
   With status Accepted
5. The Test System sends a NotifyEVChargingScheduleRequest.
   With evseId <Configured evseId>
   chargingSchedule <ChargingSchedule that exceeds the limits of the chargingSchedule provided at step 3.>
6. The CSMS responds with a NotifyEVChargingScheduleResponse.
7. The Test System sends a TransactionEventRequest.
   With triggerReason ChargingStateChanged
   transactionInfo.chargingState Charging
8. The CSMS responds with a TransactionEventResponse.
9. The CSMS sends a SetChargingProfileRequest
10. The Test System responds with a SetChargingProfileResponse
    With status Accepted
11. The Test System sends a NotifyEVChargingScheduleRequest.
    With evseId <Configured evseId>
    chargingSchedule <ChargingSchedule provided at step 9>
12. The CSMS responds with a NotifyEVChargingScheduleResponse.

Tool validations
* Step 2:
    (Message: NotifyEVChargingNeedsResponse)
    status Accepted
* Step 3:
    (Message: SetChargingProfileRequest)
    evseId <Configured evseId>
    chargingProfilePurpose TxProfile
    transactionId <Provided transactionId from before>
* Step 6:
    (Message: NotifyEVChargingScheduleResponse)
    status Rejected
* Step 9:
    (Message: SetChargingProfileRequest)
    evseId <Configured evseId>
    chargingProfilePurpose TxProfile
    transactionId <Provided transactionId from before>
* Step 12:
    (Message: NotifyEVChargingScheduleResponse)
    status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the CSMS's server certificate is verified against, at a wss://
                              address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN          - <Configured valid_idtoken_idtoken> of Authorized (default AABBCC01)
    VALID_ID_TOKEN_TYPE     - <Configured valid_idtoken_type> of Authorized (default ISO14443)
    CONFIGURED_EVSE_ID      - <Configured evseId> (default 1)
    CONFIGURED_CONNECTOR_ID - <Configured connectorId> (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201 import call
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import ChargingStateEnumType, TransactionEventEnumType, TriggerReasonEnumType

from reusable_states.authorized import authorized
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from reusable_states.iso15118_smart_charging import MOCK_EV_CHARGING_NEEDS, MOCK_EV_MAX_SCHEDULE_TUPLES
from smart_charging import validate_profile
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, now_iso, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


async def set_charging_profile_answered(cp, step):
    """Waits until the station has answered a SetChargingProfileRequest (TziChargePoint.on_set_charging_profile signals
    _received_set_charging_profile once its answer is sent; the caller clears the event before the request can come)
    and returns the request."""
    try:
        await asyncio.wait_for(cp._received_set_charging_profile.wait(), timeout=CSMS_ACTION_TIMEOUT)
    except asyncio.TimeoutError:
        raise AssertionError(
            f"Step {step}: the CSMS sent no SetChargingProfileRequest within {CSMS_ACTION_TIMEOUT} s") from None
    return cp._set_charging_profile_data


def exceeding(schedule):
    """A copy of a chargingSchedule with every limit doubled: an EV charging schedule that exceeds its limits."""
    return {**schedule, 'charging_schedule_period': [
        {**period, 'limit': period['limit'] * 2} for period in schedule['charging_schedule_period']]}


@pytest.mark.asyncio
async def test_tc_k_55():
    """Charging with load leveling based on High Level Communication - EV charging profile exceeds limits."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # Before: State is Authorized (the transaction starts), then State is EVConnectedPreSession (an Updated event of
    # that transaction), in the order of the test case
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await ev_connected_pre_session(cp, transaction_id=transaction_id)

    # 1. The Test System sends a NotifyEVChargingNeedsRequest. With evseId <Configured evseId>, maxScheduleTuples &
    #    chargingNeeds <Configured values from mock EV>
    # 2. The CSMS responds with a NotifyEVChargingNeedsResponse.
    cp._received_set_charging_profile.clear()
    needs_response = await cp.call(call.NotifyEVChargingNeeds(
        charging_needs=MOCK_EV_CHARGING_NEEDS,
        evse_id=EVSE_ID,
        max_schedule_tuples=MOCK_EV_MAX_SCHEDULE_TUPLES,
    ))
    # Tool validations step 2: status Accepted
    assert needs_response.status == 'Accepted', \
        f"Expected NotifyEVChargingNeedsResponse.status Accepted, got {needs_response.status}"

    # 3. The CSMS sends a SetChargingProfileRequest
    # 4. The Test System responds with a SetChargingProfileResponse With status Accepted
    first = await set_charging_profile_answered(cp, 3)
    # Tool validations step 3: evseId <Configured evseId>, chargingProfilePurpose TxProfile, transactionId <Provided
    # transactionId from before> (with the general tool rules)
    validate_profile(first, evse_id=EVSE_ID, purpose='TxProfile', transaction_id=transaction_id, stack_level=None)

    # 5. The Test System sends a NotifyEVChargingScheduleRequest. With evseId <Configured evseId>, chargingSchedule
    #    <ChargingSchedule that exceeds the limits of the chargingSchedule provided at step 3.>
    # 6. The CSMS responds with a NotifyEVChargingScheduleResponse.
    # The CSMS may send the SetChargingProfileRequest of its new renegotiation (step 9) as soon as it has answered.
    cp._received_set_charging_profile.clear()
    schedule_response = await cp.call(call.NotifyEVChargingSchedule(
        time_base=now_iso(),
        charging_schedule=exceeding(first['charging_profile']['charging_schedule'][0]),
        evse_id=EVSE_ID,
    ))
    # Tool validations step 6: status Rejected
    assert schedule_response.status == 'Rejected', \
        f"Expected NotifyEVChargingScheduleResponse.status Rejected, got {schedule_response.status}"

    # 7. The Test System sends a TransactionEventRequest. With triggerReason ChargingStateChanged,
    #    transactionInfo.chargingState Charging
    # 8. The CSMS responds with a TransactionEventResponse.
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.charging_state_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateEnumType.charging},
        evse={'id': EVSE_ID, 'connector_id': CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    # 9. The CSMS sends a SetChargingProfileRequest
    # 10. The Test System responds with a SetChargingProfileResponse With status Accepted
    second = await set_charging_profile_answered(cp, 9)
    # Tool validations step 9: evseId <Configured evseId>, chargingProfilePurpose TxProfile, transactionId <Provided
    # transactionId from before> (with the general tool rules)
    validate_profile(second, evse_id=EVSE_ID, purpose='TxProfile', transaction_id=transaction_id, stack_level=None)

    # 11. The Test System sends a NotifyEVChargingScheduleRequest. With evseId <Configured evseId>, chargingSchedule
    #     <ChargingSchedule provided at step 9>
    # 12. The CSMS responds with a NotifyEVChargingScheduleResponse.
    schedule_response = await cp.call(call.NotifyEVChargingSchedule(
        time_base=now_iso(),
        charging_schedule=second['charging_profile']['charging_schedule'][0],
        evse_id=EVSE_ID,
    ))
    # Tool validations step 12: status Accepted
    assert schedule_response.status == 'Accepted', \
        f"Expected NotifyEVChargingScheduleResponse.status Accepted, got {schedule_response.status}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
