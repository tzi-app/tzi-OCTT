"""
Test case name      Set Charging Profile - ChargingStationMaxProfile
Test case Id        TC_K_03_CSMS
Use case Id(s)      K01
Requirement(s)      K01.FR.31, K01.FR.38
System under test   CSMS

Requirement Details:
    K01.FR.31: The startPeriod of the first chargingSchedulePeriod in a chargingSchedule SHALL always be 0.
    K01.FR.38: chargingProfileKind SHALL NOT be Relative
        Precondition: When chargingProfilePurpose = ChargingStationMaxProfile

Description         To enable the CSMS to influence the charging power or current drawn from a specific EVSE or the
                    entire Charging Station over a period of time. The CSMS sends a SetChargingProfileRequest to the
                    Charging Station to influence the power or current drawn by EVs. The CSMS calculates a
                    ChargingSchedule to stay within certain limits, which MAY be imposed by any external system.
Purpose             To verify if the CSMS is able to send a ChargingStationMaxProfile charging profile as described at
                    the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest
   - chargingProfile.id <Configured chargingProfileId>
2. The Test System responds with a SetChargingProfileResponse with status Accepted

Tool validations
* Step 1:
    Message SetChargingProfileRequest
    evseId 0 AND
    chargingProfile.stackLevel <Configured stackLevel> AND
    chargingProfile.chargingProfilePurpose ChargingStationMaxProfile AND
    chargingProfile.chargingProfileKind Absolute
    chargingProfile.chargingSchedule.chargingRateUnit <Configured ChargingRateUnit>
    chargingProfile.chargingSchedule.duration <Configured duration>
    chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0
    chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 8.0 or 8000.0
    chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> where <Configured
        numberPhases> not 3 OR
    chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> or <omit> where
        <Configured numberPhases> 3
    chargingProfile.chargingSchedule.startSchedule <Not omitted>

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
    CONFIGURED_CHARGING_PROFILE_ID        - <Configured chargingProfileId> (default 1)
    CONFIGURED_STACK_LEVEL                - <Configured stackLevel> (default 0)
    CONFIGURED_CHARGING_RATE_UNIT         - <Configured ChargingRateUnit> (default A)
    CONFIGURED_CHARGING_SCHEDULE_DURATION - <Configured duration>, in seconds (default 300)
    CONFIGURED_NUMBER_PHASES              - <Configured numberPhases> (default 3)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from smart_charging import CHARGING_PROFILE_ID, charging_profile, validate_profile, validate_schedule
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_k_03():
    """Set Charging Profile - ChargingStationMaxProfile."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a SetChargingProfileRequest
    #    - chargingProfile.id <Configured chargingProfileId>
    # 2. The Test System responds with a SetChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': 0,
        'chargingProfile': charging_profile('ChargingStationMaxProfile', 'Absolute', 8),
    }))
    request = cp._set_charging_profile_data
    profile = request['charging_profile']

    # Tool validations step 1: evseId 0, stackLevel <Configured stackLevel>, chargingProfilePurpose
    # ChargingStationMaxProfile, chargingProfileKind Absolute (K01.FR.38), and the chargingProfile.id of step 1 (with
    # the general tool rules)
    validate_profile(request, evse_id=0, purpose='ChargingStationMaxProfile', kind='Absolute',
                     profile_id=CHARGING_PROFILE_ID)
    # The chargingSchedule (one: K01.FR.34): chargingRateUnit <Configured ChargingRateUnit>, duration <Configured
    # duration>, chargingSchedulePeriod.startPeriod 0, limit 8.0 or 8000.0, numberPhases <Configured numberPhases>
    # (or omitted where <Configured numberPhases> is 3), startSchedule <Not omitted>
    assert len(profile['charging_schedule']) == 1, \
        f"Expected one chargingSchedule (K01.FR.34), got {len(profile['charging_schedule'])}"
    validate_schedule(profile['charging_schedule'][0], amperes=8, start_schedule=True, duration=True)

    await cp.stop_when_quiet(start_task)
    await ws.close()
