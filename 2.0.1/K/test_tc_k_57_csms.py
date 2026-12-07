"""
Test case name      Renegotiating a Charging Schedule - Initiated by EV
Test case Id        TC_K_57_CSMS
Use case Id(s)      K17
Requirement(s)      K17.FR.02,K17.FR.03,K17.FR.05,K17.FR.07,K17.FR.11
System under test   CSMS

Requirement Details:
    K17.FR.02: In response to a NotifyEVChargingNeedsRequest the CSMS SHALL send a NotifyEVChargingNeedsResponse.
        Precondition: K17.FR.01
    K17.FR.03: CSMS SHALL indicate this by setting the status field in the NotifyEVChargingNeedsResponse to 'Accepted'.
        Precondition: K17.FR.02 AND If the CSMS is able to provide a charging schedule now
    K17.FR.05: CSMS SHALL indicate this by setting the status field in the NotifyEVChargingNeedsResponse to 'Processing'.
        Precondition: K17.FR.02 AND If the CSMS is able to provide a charging schedule, but needs processing time
    K17.FR.07: The CSMS SHALL send a SetChargingProfileRequest with chargingProfilePurpose = TxProfile and at most three chargingSchedule and optional salesTariff elements, that each contain no more periods than specified by maxScheduleTuples in NotifyEVChargingNeedsRequest and by device model variable SmartChargingCtrlr.PeriodsPerSchedule.
        Precondition: K17.FR.03 or K17.FR.05
    K17.FR.11: CSMS responds with NotifyEVChargingScheduleResponse with status Accepted to Charging Station.
        Precondition: K17.FR.10 AND EV charging profile is within limits of CSMS ChargingSchedule

Description         The EV signals the Charging Station that it wants to renegotiate and it provides new charging needs,
                    which the Charging Station sends to the CSMS. Based on this and other parameters, the CSMS
                    calculates a new charging schedule and sends it via SetChargingProfileRequest to Charging Station,
                    which communicates it to the EV.
Purpose             To verify if the CSMS is able to renegotiate when the EV signals the Charging Station that it wants
                    to renegotiate and it provides new charging needs, which the Charging Station sends to the CSMS.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is Authorized AND EVConnectedPreSession AND ISO15118SmartCharging

Main (Test scenario)
1. The Test System sends a NotifyEVChargingNeedsRequest.
   With evseId <Configured evseId>
   maxScheduleTuples & chargingNeeds <Configured values from mock EV>
2. The CSMS responds with a NotifyEVChargingNeedsResponse.
3. The CSMS sends a SetChargingProfileRequest
   Note(s):
   - If NotifyEVChargingNeedsResponseStatus was Processing, the Test System will wait 60 seconds for the request
4. The Test System responds with a SetChargingProfileResponse
   With status Accepted
5. The Test System sends a NotifyEVChargingScheduleRequest.
   With evseId <Configured evseId>
   chargingSchedule <ChargingSchedule provided at step 3>
6. The CSMS responds with a NotifyEVChargingScheduleResponse.

Tool validations
* Step 2:
    (Message: NotifyEVChargingNeedsResponse)
    status Accepted or Processing
* Step 3:
    (Message: SetChargingProfileRequest)
    evseId <Configured evseId>
    chargingProfilePurpose TxProfile
    transactionId <Provided transactionId from before>
* Step 6:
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

from reusable_states.authorized import authorized
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from reusable_states.iso15118_smart_charging import (
    MOCK_EV_CHARGING_NEEDS,
    MOCK_EV_MAX_SCHEDULE_TUPLES,
    PROCESSING_WAIT,
    iso15118_smart_charging,
)
from smart_charging import validate_general_rules, validate_profile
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
async def test_tc_k_57():
    """Renegotiating a Charging Schedule - Initiated by EV."""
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
    validate_general_rules((await iso15118_smart_charging(cp, transaction_id))['charging_profile'])

    # 1. The Test System sends a NotifyEVChargingNeedsRequest. With evseId <Configured evseId>, maxScheduleTuples &
    #    chargingNeeds <Configured values from mock EV>
    # 2. The CSMS responds with a NotifyEVChargingNeedsResponse.
    cp._received_set_charging_profile.clear()
    needs_response = await cp.call(call.NotifyEVChargingNeeds(
        charging_needs=MOCK_EV_CHARGING_NEEDS,
        evse_id=EVSE_ID,
        max_schedule_tuples=MOCK_EV_MAX_SCHEDULE_TUPLES,
    ))
    # Tool validations step 2: status Accepted or Processing
    assert needs_response.status in ('Accepted', 'Processing'), \
        f"Expected NotifyEVChargingNeedsResponse.status Accepted or Processing, got {needs_response.status}"

    # 3. The CSMS sends a SetChargingProfileRequest. Note(s): - If NotifyEVChargingNeedsResponseStatus was
    #    Processing, the Test System will wait 60 seconds for the request
    # 4. The Test System responds with a SetChargingProfileResponse With status Accepted
    timeout = max(CSMS_ACTION_TIMEOUT, PROCESSING_WAIT) if needs_response.status == 'Processing' \
        else CSMS_ACTION_TIMEOUT
    request = await set_charging_profile_answered(cp, 3, timeout)
    # Tool validations step 3: evseId <Configured evseId>, chargingProfilePurpose TxProfile, transactionId <Provided
    # transactionId from before> (with the general tool rules)
    validate_profile(request, evse_id=EVSE_ID, purpose='TxProfile', transaction_id=transaction_id, stack_level=None)

    # 5. The Test System sends a NotifyEVChargingScheduleRequest. With evseId <Configured evseId>, chargingSchedule
    #    <ChargingSchedule provided at step 3>
    # 6. The CSMS responds with a NotifyEVChargingScheduleResponse.
    schedule_response = await cp.call(call.NotifyEVChargingSchedule(
        time_base=now_iso(),
        charging_schedule=request['charging_profile']['charging_schedule'][0],
        evse_id=EVSE_ID,
    ))
    # Tool validations step 6: status Accepted
    assert schedule_response.status == 'Accepted', \
        f"Expected NotifyEVChargingScheduleResponse.status Accepted, got {schedule_response.status}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
