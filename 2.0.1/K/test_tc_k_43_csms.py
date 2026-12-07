"""
Test case name      Get Composite Schedule - Specific EVSE
Test case Id        TC_K_43_CSMS
Use case Id(s)      K08
Requirement(s)      K08.FR.01
System under test   CSMS

Requirement Details:
    K08.FR.01: The CSMS MAY request the Charging Station to report the CompositeSchedule by sending GetCompositeScheduleRequest.

Description         The CSMS requests a composite schedule which is a combination of local limits and the prevailing
                    Charging Profiles of the different chargingProfilePurposes and stack levels.
Purpose             To verify if the CSMS is able to calculate request a composite schedule from the Charging Station
                    for a specific EVSE.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a GetCompositeScheduleRequest
2. The Test System responds with a GetCompositeScheduleResponse
   With status Accepted
   schedule.evseId 1
   schedule.duration is 300
   schedule.chargingRateUnit <Specified chargingRateUnit from step 1>
   schedule.chargingSchedulePeriod[0].startPeriod 0
   Note: Multiply limit by 1000 if chargingRateUnit is W
   schedule.chargingSchedulePeriod[0].limit 10

Tool validations
* Step 1:
    (Message: GetCompositeScheduleRequest)
    evseId 1
    duration is <Configured duration>
    chargingRateUnit <Configured chargingRateUnit>

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: schedule.duration is the duration of the GetCompositeScheduleRequest, <Configured
duration>, since the Charging Station calculates the schedule up to the requested duration (K08.FR.02). The test case
has 300, the default of <Configured duration>.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                          - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                      - the address of the CSMS for security profile 1, the station's profile
                                            (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                           - the CA certificate that the CSMS's server certificate is verified against,
                                            at a wss:// address (default certs/ca.pem)
    CP201_SP1                             - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD                - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_CHARGING_SCHEDULE_DURATION - <Configured duration>, in seconds (default 300)
    CONFIGURED_CHARGING_RATE_UNIT         - <Configured chargingRateUnit> (default A)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.routing import on
from ocpp.v201 import call_result
from ocpp.v201.enums import Action

from smart_charging import CHARGING_RATE_UNIT, DURATION, limit_of
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, now_iso, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# evseId 1 (the test case's own value, not <Configured evseId>)
COMPOSITE_SCHEDULE_EVSE_ID = 1


class SmartChargingMockCP(TziChargePoint):
    """Answers a GetCompositeScheduleRequest with status Accepted and the schedule of step 2: from now, for the
    requested duration, in the requested chargingRateUnit, one period from 0 with limit 10 (A) or 10000 (W)."""

    @on(Action.get_composite_schedule)
    async def on_get_composite_schedule(self, duration, evse_id, charging_rate_unit=None, **kwargs):
        logging.info(f"Received GetCompositeScheduleRequest: duration={duration}, evse_id={evse_id}, "
                     f"charging_rate_unit={charging_rate_unit}")
        self._get_composite_schedule_data = {
            'duration': duration,
            'evse_id': evse_id,
            'charging_rate_unit': charging_rate_unit,
        }
        self.signal_after_answer(self._received_get_composite_schedule)
        unit = charging_rate_unit or CHARGING_RATE_UNIT
        return call_result.GetCompositeSchedule(
            status=self._get_composite_schedule_response_status,
            schedule={
                'evse_id': evse_id,
                'duration': duration,
                'schedule_start': now_iso(),
                'charging_rate_unit': unit,
                # Note: Multiply limit by 1000 if chargingRateUnit is W
                'charging_schedule_period': [{'start_period': 0, 'limit': limit_of(10, unit)}],
            },
        )


@pytest.mark.asyncio
async def test_tc_k_43():
    """Get Composite Schedule - Specific EVSE."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = SmartChargingMockCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a GetCompositeScheduleRequest
    # 2. The Test System responds with a GetCompositeScheduleResponse With status Accepted, schedule.evseId 1,
    #    schedule.duration (the requested one), schedule.chargingRateUnit <Specified chargingRateUnit from step 1>,
    #    schedule.chargingSchedulePeriod[0].startPeriod 0 and .limit 10 (multiplied by 1000 if chargingRateUnit is W)
    await cp.wait_for_request(cp._received_get_composite_schedule, send_call(cp_id, 'GetCompositeSchedule', {
        'duration': DURATION,
        'chargingRateUnit': CHARGING_RATE_UNIT,
        'evseId': COMPOSITE_SCHEDULE_EVSE_ID,
    }))
    request = cp._get_composite_schedule_data

    # Tool validations step 1: evseId 1, duration is <Configured duration>, chargingRateUnit <Configured
    # chargingRateUnit>
    assert request['evse_id'] == COMPOSITE_SCHEDULE_EVSE_ID, \
        f"Expected evseId {COMPOSITE_SCHEDULE_EVSE_ID}, got {request['evse_id']}"
    assert request['duration'] == DURATION, f"Expected duration {DURATION}, got {request['duration']}"
    assert request['charging_rate_unit'] == CHARGING_RATE_UNIT, \
        f"Expected chargingRateUnit {CHARGING_RATE_UNIT}, got {request['charging_rate_unit']}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
