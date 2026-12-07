"""
Test case name      Renegotiating a Charging Schedule - Initiated by CSMS - Send NotifyEVChargingNeeds
Test case Id        TC_K_59_CSMS
Use case Id(s)      K16
Requirement(s)      K16.FR.12
System under test   CSMS

Requirement Details:
    K16.FR.12: The CSMS SHALL send a SetChargingProfileRequest.
        Precondition: K16.FR.09 AND Charging Station sends a NotifyEVChargingNeedsRequest

Description         The CSMS sends a SetChargingProfileRequest to the Charging Station to influence the power or current
                    drawn by the EV. The CSMS calculates a ChargingSchedule to stay within limits which MAY be imposed
                    by an external system.
Purpose             To verify if the CSMS is able to handle a Charging Stations resending the charging needs of the EV.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is Authorized AND EVConnectedPreSession AND ISO15118SmartCharging

Main (Test scenario)
Manual Action: Trigger SetChargingProfile
   evseId <Configured evseId>
   chargingProfilePurpose TxProfile
   transactionId <Provided transactionId from before>
1. The CSMS sends a SetChargingProfileRequest
2. The Test System responds with a SetChargingProfileResponse
   With status Accepted
3. The Test System sends a NotifyEVChargingNeedsRequest.
   With evseId <Configured evseId>
   maxScheduleTuples & chargingNeeds <Configured values from mock EV>
4. The CSMS responds with a NotifyEVChargingNeedsResponse.
5. The CSMS sends a SetChargingProfileRequest
   Note(s):
   - If NotifyEVChargingNeedsResponseStatus was Processing, the Test System will wait 60 seconds for the request
6. The Test System responds with a SetChargingProfileResponse
   With status Accepted
7. The Test System sends a NotifyEVChargingScheduleRequest.
   With evseId <Configured evseId>
   chargingSchedule <ChargingSchedule provided at step 3>
8. The CSMS responds with a NotifyEVChargingScheduleResponse.

Tool validations
* Step 1:
    (Message: SetChargingProfileRequest)
    evseId <Configured evseId>
    chargingProfilePurpose TxProfile
    transactionId <Provided transactionId from before>
* Step 4:
    (Message: NotifyEVChargingNeedsResponse)
    status Accepted or Processing
* Step 5:
    (Message: SetChargingProfileRequest)
    evseId <Configured evseId>
    chargingProfilePurpose TxProfile
    transactionId <Provided transactionId from before>
* Step 8:
    (Message: NotifyEVChargingScheduleResponse)
    status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: step 7 sends the ChargingSchedule of the SetChargingProfileRequest of step 5. Step 3, the
NotifyEVChargingNeedsRequest, has none; the EV charging profile is to be within the boundaries of the ChargingSchedule
that the CSMS sent last (K16.FR.04, K16.FR.05).

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                  - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1              - the address of the CSMS for security profile 1, the station's profile
                                    (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                   - the CA certificate that the CSMS's server certificate is verified against, at a
                                    wss:// address (default certs/ca.pem)
    CP201_SP1                     - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD        - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                - <Configured valid_idtoken_idtoken> of Authorized (default AABBCC01)
    VALID_ID_TOKEN_TYPE           - <Configured valid_idtoken_type> of Authorized (default ISO14443)
    CONFIGURED_EVSE_ID            - <Configured evseId> (default 1)
    CONFIGURED_CONNECTOR_ID       - <Configured connectorId> (default 1)
    CONFIGURED_CHARGING_RATE_UNIT - the chargingRateUnit of the charging profile of the Manual Action (default A)
    CONFIGURED_NUMBER_PHASES      - the numberPhases of the charging profile of the Manual Action (default 3)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201 import call

from reusable_states.authorized import authorized
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from reusable_states.iso15118_smart_charging import (
    MOCK_EV_CHARGING_NEEDS,
    MOCK_EV_MAX_SCHEDULE_TUPLES,
    PROCESSING_WAIT,
    iso15118_smart_charging,
)
from smart_charging import charging_profile, validate_general_rules, validate_profile
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, now_iso, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


async def set_charging_profile_answered(cp, step, timeout):
    """Waits until the station has answered a SetChargingProfileRequest (TziChargePoint.on_set_charging_profile signals
    _received_set_charging_profile once its answer is sent; the caller clears the event before the request can come)
    and returns the request."""
    try:
        await asyncio.wait_for(cp._received_set_charging_profile.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        raise AssertionError(f"Step {step}: the CSMS sent no SetChargingProfileRequest within {timeout} s") from None
    return cp._set_charging_profile_data


@pytest.mark.asyncio
async def test_tc_k_59():
    """Renegotiating a Charging Schedule - Initiated by CSMS - Send NotifyEVChargingNeeds."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # Before: State is Authorized (the transaction starts) AND EVConnectedPreSession (an Updated event of that
    # transaction) AND ISO15118SmartCharging, in the order of the test case; the general tool rules for the charging
    # profile of the CSMS in ISO15118SmartCharging
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await ev_connected_pre_session(cp, transaction_id=transaction_id)
    tx_profile = (await iso15118_smart_charging(cp, transaction_id))['charging_profile']
    validate_general_rules(tx_profile)

    # Manual Action: Trigger SetChargingProfile evseId <Configured evseId>, chargingProfilePurpose TxProfile,
    # transactionId <Provided transactionId from before>: a new TxProfile for the transaction that replaces the one of
    # ISO15118SmartCharging, with its id and stackLevel (K01.FR.05; another id with the same stackLevel and
    # transactionId would break K01.FR.39)
    # 1. The CSMS sends a SetChargingProfileRequest
    # 2. The Test System responds with a SetChargingProfileResponse With status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxProfile', 'Relative', 10, profile_id=tx_profile['id'], duration=False,
                                            stackLevel=tx_profile['stack_level'], transactionId=transaction_id),
    }))
    first = cp._set_charging_profile_data
    # Tool validations step 1: evseId <Configured evseId>, chargingProfilePurpose TxProfile, transactionId <Provided
    # transactionId from before> (with the general tool rules)
    validate_profile(first, evse_id=EVSE_ID, purpose='TxProfile', transaction_id=transaction_id, stack_level=None)

    # 3. The Test System sends a NotifyEVChargingNeedsRequest. With evseId <Configured evseId>, maxScheduleTuples &
    #    chargingNeeds <Configured values from mock EV>
    # 4. The CSMS responds with a NotifyEVChargingNeedsResponse.
    cp._received_set_charging_profile.clear()
    needs_response = await cp.call(call.NotifyEVChargingNeeds(
        charging_needs=MOCK_EV_CHARGING_NEEDS,
        evse_id=EVSE_ID,
        max_schedule_tuples=MOCK_EV_MAX_SCHEDULE_TUPLES,
    ))
    # Tool validations step 4: status Accepted or Processing
    assert needs_response.status in ('Accepted', 'Processing'), \
        f"Expected NotifyEVChargingNeedsResponse.status Accepted or Processing, got {needs_response.status}"

    # 5. The CSMS sends a SetChargingProfileRequest. Note(s): - If NotifyEVChargingNeedsResponseStatus was
    #    Processing, the Test System will wait 60 seconds for the request
    # 6. The Test System responds with a SetChargingProfileResponse With status Accepted
    timeout = max(CSMS_ACTION_TIMEOUT, PROCESSING_WAIT) if needs_response.status == 'Processing' \
        else CSMS_ACTION_TIMEOUT
    second = await set_charging_profile_answered(cp, 5, timeout)
    # Tool validations step 5: evseId <Configured evseId>, chargingProfilePurpose TxProfile, transactionId <Provided
    # transactionId from before> (with the general tool rules)
    validate_profile(second, evse_id=EVSE_ID, purpose='TxProfile', transaction_id=transaction_id, stack_level=None)

    # 7. The Test System sends a NotifyEVChargingScheduleRequest. With evseId <Configured evseId>, chargingSchedule
    #    <ChargingSchedule provided at step 3>: the one of step 5, the schedule that the CSMS sent last (K16.FR.04)
    # 8. The CSMS responds with a NotifyEVChargingScheduleResponse.
    schedule_response = await cp.call(call.NotifyEVChargingSchedule(
        time_base=now_iso(),
        charging_schedule=second['charging_profile']['charging_schedule'][0],
        evse_id=EVSE_ID,
    ))
    # Tool validations step 8: status Accepted
    assert schedule_response.status == 'Accepted', \
        f"Expected NotifyEVChargingScheduleResponse.status Accepted, got {schedule_response.status}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
