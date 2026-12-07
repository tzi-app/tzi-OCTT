"""
Test case name      Set Charging Profile - TxDefaultProfile - Specific EVSE
Test case Id        TC_K_01_CSMS
Use case Id(s)      K01
Requirement(s)      K01.FR.31
System under test   CSMS

Requirement Details:
    K01.FR.31: The startPeriod of the first chargingSchedulePeriod in a chargingSchedule SHALL always be 0.

Description         To enable the CSMS to influence the charging power or current drawn from a specific EVSE or the
                    entire Charging Station over a period of time. The CSMS sends a SetChargingProfileRequest to the
                    Charging Station to influence the power or current drawn by EVs. The CSMS calculates a
                    ChargingSchedule to stay within certain limits, which MAY be imposed by any external system.
Purpose             To verify if the CSMS is able to send a TxDefaultProfile charging profile for a specific EVSE as
                    described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest with
   - chargingProfile.id <Configured chargingProfileId>
2. The Test System responds with a SetChargingProfileResponse with status Accepted

Tool validations
* Step 1:
    Message SetChargingProfileRequest
    evseId <Configured evseId> AND
    chargingProfile.stackLevel <Configured stackLevel> AND
    chargingProfile.chargingProfilePurpose TxDefaultProfile AND
    chargingProfile.chargingProfileKind Absolute AND
    chargingProfile.validFrom now AND
    chargingProfile.validTo now + <Configured Charging Schedule Duration> AND
    chargingProfile.chargingSchedule.startSchedule now AND
    chargingProfile.chargingSchedule.chargingRateUnit <Configured chargingRateUnit> AND
    chargingProfile.chargingSchedule.duration <Configured duration> AND
    chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0 AND
    chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 6.0 or 6000.0 AND
    chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> where <Configured
        numberPhases> not 3 OR
    chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> or <omit> where
        <Configured numberPhases> 3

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
    CONFIGURED_EVSE_ID                    - <Configured evseId> (default 1)
    CONFIGURED_CHARGING_PROFILE_ID        - <Configured chargingProfileId> (default 1)
    CONFIGURED_STACK_LEVEL                - <Configured stackLevel> (default 0)
    CONFIGURED_CHARGING_RATE_UNIT         - <Configured chargingRateUnit> (default A)
    CONFIGURED_CHARGING_SCHEDULE_DURATION - <Configured Charging Schedule Duration> and <Configured duration>, in
                                            seconds (default 300)
    CONFIGURED_NUMBER_PHASES              - <Configured numberPhases> (default 3)
"""
import asyncio
import logging
import os
import sys
import time
from datetime import timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from smart_charging import (
    CHARGING_PROFILE_ID,
    DURATION,
    charging_profile,
    validate_profile,
    validate_schedule,
    validate_validity,
)
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, now_iso, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


@pytest.mark.asyncio
async def test_tc_k_01():
    """Set Charging Profile - TxDefaultProfile - Specific EVSE."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a SetChargingProfileRequest with
    #    - chargingProfile.id <Configured chargingProfileId>
    # 2. The Test System responds with a SetChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxDefaultProfile', 'Absolute', 6, validFrom=now_iso(),
                                            validTo=now_iso(timedelta(seconds=DURATION))),
    }))
    request = cp._set_charging_profile_data
    profile = request['charging_profile']

    # Tool validations step 1: evseId <Configured evseId>, stackLevel <Configured stackLevel>, chargingProfilePurpose
    # TxDefaultProfile, chargingProfileKind Absolute, and the chargingProfile.id of step 1 (with the general tool
    # rules: startPeriods increasing, phaseToUse only with numberPhases 1)
    validate_profile(request, evse_id=EVSE_ID, purpose='TxDefaultProfile', kind='Absolute',
                     profile_id=CHARGING_PROFILE_ID)
    # validFrom now AND validTo now + <Configured Charging Schedule Duration>
    validate_validity(profile)
    # The chargingSchedule (one: K01.FR.34): startSchedule now, chargingRateUnit <Configured chargingRateUnit>,
    # duration <Configured duration>, chargingSchedulePeriod.startPeriod 0, limit 6.0 or 6000.0, numberPhases
    # <Configured numberPhases> (or omitted where <Configured numberPhases> is 3)
    assert len(profile['charging_schedule']) == 1, \
        f"Expected one chargingSchedule (K01.FR.34), got {len(profile['charging_schedule'])}"
    validate_schedule(profile['charging_schedule'][0], amperes=6, start_schedule='now', duration=True)

    await cp.stop_when_quiet(start_task)
    await ws.close()
