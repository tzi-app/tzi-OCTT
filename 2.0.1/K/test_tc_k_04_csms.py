"""
Test case name      Replace charging profile - With chargingProfileId
Test case Id        TC_K_04_CSMS
Use case Id(s)      n/a
Requirement(s)      n/a
System under test   CSMS

Description         To enable the CSMS to influence the charging power or current drawn from a specific EVSE or the
                    entire Charging Station over a period of time. The CSMS sends a SetChargingProfileRequest to the
                    Charging Station to influence the power or current drawn by EVs. The CSMS calculates a
                    ChargingSchedule to stay within certain limits, which MAY be imposed by any external system.
Purpose             To verify if the CSMS is able to replace a charging profile with the same ProfileKind, Purpose, and
                    stackLevel, but a different limit.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest with
   chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 8.0 or 8000.0
2. The Test System responds with a SetChargingProfileResponse with status Accepted
3. The CSMS sends a SetChargingProfileRequest with
   chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 6.0 or 6000.0
4. The Test System responds with a SetChargingProfileResponse with status Accepted

Tool validations
* Step 1:
    Message SetChargingProfileRequest
    chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0 AND
    chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 8.0 (A) or 8000.0 (W)
    The chargingSchedule contains only one chargingSchedulePeriod
* Step 3:
    Message SetChargingProfileRequest
    chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0 AND
    chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 6.0 (A) or 6000.0 (W)
    The chargingSchedule contains only one chargingSchedulePeriod
* Step 1/3:
    Message SetChargingProfileRequest
    chargingProfile.id <Same id for both chargingProfiles>
    chargingProfile.chargingSchedule.startSchedule must NOT be omitted.
    chargingProfile.stackLevel <Configured stackLevel> AND
    chargingProfile.chargingProfilePurpose <Equal value for both profiles> AND (TxDefaultProfile OR
        ChargingStationMaxProfile)
    chargingProfile.chargingProfileKind <Equal value for both profiles> AND
    If chargingProfile.chargingProfilePurpose is TxDefaultProfile then chargingProfile.chargingProfileKind must be
        Absolute OR Recurring
    If chargingProfile.chargingProfilePurpose is ChargingStationMaxProfile then chargingProfile.chargingProfileKind
        must be Absolute
    If chargingProfile.chargingProfileKind is Recurring then chargingProfile.recurrencyKind must NOT be omitted, else
        omitted

    The received Charging Profiles must comply with the requirements defined at part 2 specification.

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                          - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                      - the address of the CSMS for security profile 1, the station's profile
                                            (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                           - the CA certificate that the CSMS's server certificate is verified against,
                                            at a wss:// address (default certs/ca.pem)
    CP201_SP1                             - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD                - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID                    - the EVSE of the charging profiles that the CSMS is asked for (default 1)
    CONFIGURED_CHARGING_PROFILE_ID        - the id of the charging profiles that the CSMS is asked for (default 1)
    CONFIGURED_STACK_LEVEL                - <Configured stackLevel> (default 0)
    CONFIGURED_CHARGING_RATE_UNIT         - the chargingRateUnit of the charging profiles that the CSMS is asked for
                                            (default A)
    CONFIGURED_CHARGING_SCHEDULE_DURATION - the duration of the charging schedules that the CSMS is asked for, in
                                            seconds (default 300)
    CONFIGURED_NUMBER_PHASES              - the numberPhases of the charging profiles that the CSMS is asked for
                                            (default 3)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from smart_charging import charging_profile, validate_part_2_requirements, validate_profile, validate_schedule
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


@pytest.mark.asyncio
async def test_tc_k_04():
    """Replace charging profile - With chargingProfileId."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a SetChargingProfileRequest with
    #    chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 8.0 or 8000.0
    # 2. The Test System responds with a SetChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxDefaultProfile', 'Absolute', 8),
    }))
    first = cp._set_charging_profile_data

    # 3. The CSMS sends a SetChargingProfileRequest with
    #    chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 6.0 or 6000.0: the same charging profile (id,
    #    chargingProfileKind, chargingProfilePurpose and stackLevel) with another limit, which replaces the first one
    #    (K01.FR.05)
    # 4. The Test System responds with a SetChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxDefaultProfile', 'Absolute', 6),
    }))
    second = cp._set_charging_profile_data

    for step, request, amperes in ((1, first, 8), (3, second, 6)):
        profile = request['charging_profile']
        # Step 1/3: the received Charging Profiles must comply with the requirements defined at part 2 specification
        # (with the general tool rules); among them one chargingSchedule (K01.FR.34)
        validate_part_2_requirements(profile, evse_id=request['evse_id'])
        schedule = profile['charging_schedule'][0]
        # Step 1 / step 3: chargingSchedulePeriod.startPeriod 0 AND limit 8.0 (A) or 8000.0 (W) / 6.0 (A) or 6000.0
        # (W); the chargingSchedule contains only one chargingSchedulePeriod
        validate_schedule(schedule, amperes=amperes, charging_rate_unit=None, number_phases=False)
        assert len(schedule['charging_schedule_period']) == 1, \
            f"Step {step}: expected one chargingSchedulePeriod, got {len(schedule['charging_schedule_period'])}"
        # Step 1/3: chargingSchedule.startSchedule must NOT be omitted, stackLevel <Configured stackLevel>
        validate_schedule(schedule, start_schedule=True, charging_rate_unit=None)
        validate_profile(request)
        # Step 1/3: chargingProfilePurpose TxDefaultProfile OR ChargingStationMaxProfile; if TxDefaultProfile then
        # chargingProfileKind Absolute OR Recurring, if ChargingStationMaxProfile then Absolute (the recurrencyKind
        # rule is part of validate_part_2_requirements)
        purpose, kind = profile.get('charging_profile_purpose'), profile.get('charging_profile_kind')
        assert purpose in ('TxDefaultProfile', 'ChargingStationMaxProfile'), \
            f"Step {step}: expected chargingProfilePurpose TxDefaultProfile or ChargingStationMaxProfile, got {purpose}"
        allowed_kinds = ('Absolute', 'Recurring') if purpose == 'TxDefaultProfile' else ('Absolute',)
        assert kind in allowed_kinds, \
            f"Step {step}: expected chargingProfileKind {' or '.join(allowed_kinds)} for a {purpose}, got {kind}"

    # Step 1/3: chargingProfile.id <Same id for both chargingProfiles>, chargingProfilePurpose and chargingProfileKind
    # <Equal value for both profiles>
    first_profile, second_profile = first['charging_profile'], second['charging_profile']
    for name, field in (('id', 'id'), ('chargingProfilePurpose', 'charging_profile_purpose'),
                        ('chargingProfileKind', 'charging_profile_kind')):
        assert first_profile.get(field) == second_profile.get(field), \
            f"Expected the same chargingProfile.{name} in both profiles, got {first_profile.get(field)} and " \
            f"{second_profile.get(field)}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
