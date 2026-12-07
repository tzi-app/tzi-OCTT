"""
Test case name      Set Charging Profile - Not Supported
Test case Id        TC_K_15_CSMS
Use case Id(s)      K01
Requirement(s)      N/a
System under test   CSMS

Description         To enable the CSMS to influence the charging power or current drawn from a specific EVSE or the
                    entire Charging Station over a period of time. The CSMS sends a SetChargingProfileRequest to the
                    Charging Station to influence the power or current drawn by EVs. The CSMS calculates a
                    ChargingSchedule to stay within certain limits, which MAY be imposed by any external system.
Purpose             To verify if the CSMS is able to send a Profile, while the charging station does not support
                    chargingprofiles, and read the response as described at the OCPP specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest with:
   evseId <Configured evseId> AND
   chargingProfile.stackLevel <Configured stackLevel> AND
   chargingProfile.chargingProfilePurpose TxDefaultProfile AND
   chargingProfile.chargingProfileKind Absolute AND
   chargingProfile.chargingSchedule.startSchedule <Not omitted> AND
   chargingProfile.chargingSchedule.chargingRateUnit <Configured ChargingRateUnit> AND
   chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0 AND
   chargingProfile.chargingSchedule.duration <Configured duration>
   chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 6.0 or 6000.0 AND
   chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> where <Configured
       numberPhases> not 3 OR
   chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> or <omit> where
       <Configured numberPhases> 3
2. The Test System responds with RPC Framework: CALLERROR: NotSupported.

Tool validations
* Step 1:
    Message SetChargingProfileRequest
    evseId <Configured evseId> AND
    chargingProfile.stackLevel <Configured stackLevel> AND
    chargingProfile.chargingProfilePurpose TxDefaultProfile AND
    chargingProfile.chargingProfileKind Absolute AND
    chargingProfile.chargingSchedule.startSchedule <Not omitted> AND
    chargingProfile.chargingSchedule.chargingRateUnit <Configured ChargingRateUnit> AND
    chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0 AND
    chargingProfile.chargingSchedule.duration <Configured duration>
    chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 6.0 or 6000.0 AND
    chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Following the specification: where <Configured numberPhases> is 3, numberPhases may also be omitted, as step 1 has
it: a Charging Station takes an omitted numberPhases as 3 on an AC EVSE (K01.FR.49). The tool validation of step 1
requires <Configured numberPhases>.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                          - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                      - the address of the CSMS for security profile 1, the station's profile
                                            (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                           - the CA certificate that the CSMS's server certificate is verified against,
                                            at a wss:// address (default certs/ca.pem)
    CP201_SP1                             - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD                - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID                    - <Configured evseId> (default 1)
    CONFIGURED_CHARGING_PROFILE_ID        - the id of the charging profile that the CSMS is asked for (default 1)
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

from ocpp.exceptions import NotSupportedError
from ocpp.routing import on
from ocpp.v201.enums import Action

from smart_charging import charging_profile, validate_profile, validate_schedule
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


class SmartChargingNotSupportedCP(TziChargePoint):
    """A Charging Station without smart charging: it answers a SetChargingProfileRequest with CALLERROR NotSupported
    (K01.FR.29)."""

    @on(Action.set_charging_profile)
    async def on_set_charging_profile(self, evse_id, charging_profile, **kwargs):
        logging.info(f"Received SetChargingProfileRequest: evse_id={evse_id}, charging_profile={charging_profile}")
        self._set_charging_profile_data = {'evse_id': evse_id, 'charging_profile': charging_profile}
        # Set once the CALLERROR has been sent (TziChargePoint._send)
        self.signal_after_answer(self._received_set_charging_profile)
        raise NotSupportedError(description="Smart charging is not supported by this Charging Station")


@pytest.mark.asyncio
async def test_tc_k_15():
    """Set Charging Profile - Not Supported."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = SmartChargingNotSupportedCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a SetChargingProfileRequest with: evseId <Configured evseId>, a TxDefaultProfile ...
    # 2. The Test System responds with RPC Framework: CALLERROR: NotSupported.
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxDefaultProfile', 'Absolute', 6),
    }))
    request = cp._set_charging_profile_data
    profile = request['charging_profile']

    # Tool validations step 1: evseId <Configured evseId>, stackLevel <Configured stackLevel>, chargingProfilePurpose
    # TxDefaultProfile, chargingProfileKind Absolute (with the general tool rules)
    validate_profile(request, evse_id=EVSE_ID, purpose='TxDefaultProfile', kind='Absolute')
    # The chargingSchedule (one: K01.FR.34): startSchedule <Not omitted>, chargingRateUnit <Configured
    # ChargingRateUnit>, chargingSchedulePeriod.startPeriod 0, duration <Configured duration>, limit 6.0 or 6000.0,
    # numberPhases <Configured numberPhases> (or omitted where <Configured numberPhases> is 3: K01.FR.49)
    assert len(profile['charging_schedule']) == 1, \
        f"Expected one chargingSchedule (K01.FR.34), got {len(profile['charging_schedule'])}"
    validate_schedule(profile['charging_schedule'][0], amperes=6, start_schedule=True, duration=True)

    await cp.stop_when_quiet(start_task)
    await ws.close()
