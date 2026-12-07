"""
Test case name      Renegotiating a Charging Schedule - Initiated by CSMS
Test case Id        TC_K_58_CSMS
Use case Id(s)      K16
Requirement(s)      K16.FR.06
System under test   CSMS

Requirement Details:
    K16.FR.06: CSMS responds with NotifyEVChargingScheduleResponse with status Accepted to Charging Station.
        Precondition: K16.FR.05 AND EV charging profile is within limits of CSMS ChargingSchedule

Description         The CSMS sends a SetChargingProfileRequest to the Charging Station to influence the power or current
                    drawn by the EV. The CSMS calculates a ChargingSchedule to stay within limits which MAY be imposed
                    by an external system.
Purpose             To verify if the CSMS is able to renegotiate power/current drawn by the EV.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is Authorized AND EVConnectedPreSession AND ISO15118SmartCharging

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest
2. The Test System responds with a SetChargingProfileResponse
   With status Accepted
3. The Test System sends a NotifyEVChargingScheduleRequest.
   With evseId <Configured evseId>
   chargingSchedule <ChargingSchedule provided at step 1>
4. The CSMS responds with a NotifyEVChargingScheduleResponse.

Tool validations
* Step 1:
    (Message: SetChargingProfileRequest)
    evseId <Configured evseId>
    chargingProfilePurpose TxProfile
    transactionId <Provided transactionId from before>
* Step 4:
    (Message: NotifyEVChargingScheduleResponse)
    status Accepted

Post scenario validations:
N/a

--- Not part of the official test case ---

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
    CONFIGURED_CHARGING_RATE_UNIT - the chargingRateUnit of the charging profile that the CSMS is asked for (default A)
    CONFIGURED_NUMBER_PHASES      - the numberPhases of the charging profile that the CSMS is asked for (default 3)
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
from reusable_states.iso15118_smart_charging import iso15118_smart_charging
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


@pytest.mark.asyncio
async def test_tc_k_58():
    """Renegotiating a Charging Schedule - Initiated by CSMS."""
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

    # 1. The CSMS sends a SetChargingProfileRequest: a new TxProfile for the transaction that replaces the one of
    #    ISO15118SmartCharging, with its id and stackLevel (K01.FR.05). A TxProfile with another id and the same
    #    stackLevel and transactionId would break K01.FR.39.
    # 2. The Test System responds with a SetChargingProfileResponse With status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxProfile', 'Relative', 10, profile_id=tx_profile['id'], duration=False,
                                            stackLevel=tx_profile['stack_level'], transactionId=transaction_id),
    }))
    request = cp._set_charging_profile_data
    # Tool validations step 1: evseId <Configured evseId>, chargingProfilePurpose TxProfile, transactionId <Provided
    # transactionId from before> (with the general tool rules)
    validate_profile(request, evse_id=EVSE_ID, purpose='TxProfile', transaction_id=transaction_id, stack_level=None)

    # 3. The Test System sends a NotifyEVChargingScheduleRequest. With evseId <Configured evseId>, chargingSchedule
    #    <ChargingSchedule provided at step 1>
    # 4. The CSMS responds with a NotifyEVChargingScheduleResponse.
    schedule_response = await cp.call(call.NotifyEVChargingSchedule(
        time_base=now_iso(),
        charging_schedule=request['charging_profile']['charging_schedule'][0],
        evse_id=EVSE_ID,
    ))
    # Tool validations step 4: status Accepted
    assert schedule_response.status == 'Accepted', \
        f"Expected NotifyEVChargingScheduleResponse.status Accepted, got {schedule_response.status}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
