"""
Test case name      EMS Control - Set / Update External Charging Limit (not on a transaction) -
                    ChargingStationExternalConstraints in report
Test case Id        TC_K_52_CSMS
Use case Id(s)      K12
Requirement(s)      N/a
System under test   CSMS

Description         A charging schedule or charging limit can be removed by an external system on the Charging Station.
                    An external control system sends a signal to release a previously imposed charging limit to a
                    Charging Station. The Charging Station notifies the CSMS about this.
Purpose             To verify if the CSMS is able to correctly receive the report when a charging limit has been
                    externally changed in a charging station as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a GetChargingProfilesRequest
2. The Test System responds with a GetChargingProfilesResponse with
   - status Accepted
3. The Test System sends a ReportChargingProfilesRequest with
   - requestId Generated Id
   - chargingProfile.chargingProfilePurpose ChargingStationExternalConstraints
4. The CSMS responds with a ReportChargingProfilesResponse

Tool validations
N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                  - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1              - the address of the CSMS for security profile 1, the station's profile
                                    (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                   - the CA certificate that the CSMS's server certificate is verified against, at a
                                    wss:// address (default certs/ca.pem)
    CP201_SP1                     - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD        - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID            - the EVSE of the external charging limit (default 1)
    CONFIGURED_STACK_LEVEL        - the stackLevel of the charging profile that the Test System reports (default 0)
    CONFIGURED_CHARGING_RATE_UNIT - the chargingRateUnit of the charging profile that the Test System reports
                                    (default A)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.routing import on
from ocpp.v201 import call, call_result
from ocpp.v201.enums import Action, ChargingLimitSourceEnumType

from smart_charging import reported_charging_profile
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])

# The id of the ChargingStationExternalConstraints profile of the external limit: negative, as RECOMMENDED, so that
# it cannot clash with the id of a charging profile of the CSMS (K12.FR.05)
EXTERNAL_CONSTRAINTS_PROFILE_ID = -1


class SmartChargingMockCP(TziChargePoint):
    """Answers a GetChargingProfilesRequest with status Accepted."""

    @on(Action.get_charging_profiles)
    async def on_get_charging_profiles(self, request_id, charging_profile, evse_id=None, **kwargs):
        logging.info(f"Received GetChargingProfilesRequest: request_id={request_id}, evse_id={evse_id}, "
                     f"charging_profile={charging_profile}")
        self._get_charging_profiles_data = {
            'request_id': request_id,
            'charging_profile': charging_profile,
            'evse_id': evse_id,
        }
        self.signal_after_answer(self._received_get_charging_profiles)
        return call_result.GetChargingProfiles(status=self._get_charging_profiles_response_status)


@pytest.mark.asyncio
async def test_tc_k_52():
    """EMS Control - Set / Update External Charging Limit - ChargingStationExternalConstraints in report."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = SmartChargingMockCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a GetChargingProfilesRequest
    # 2. The Test System responds with a GetChargingProfilesResponse with
    #    - status Accepted
    await cp.wait_for_request(cp._received_get_charging_profiles, send_call(cp_id, 'GetChargingProfiles', {
        'requestId': 1,
        'evseId': EVSE_ID,
        'chargingProfile': {'chargingProfilePurpose': 'ChargingStationExternalConstraints'},
    }))
    request = cp._get_charging_profiles_data

    # 3. The Test System sends a ReportChargingProfilesRequest with
    #    - requestId Generated Id: the requestId that the CSMS generated for its request (K09.FR.01)
    #    - chargingProfile.chargingProfilePurpose ChargingStationExternalConstraints: the limit that an external
    #      system (EMS) has set on the EVSE (K12.FR.05)
    # 4. The CSMS responds with a ReportChargingProfilesResponse
    await cp.call(call.ReportChargingProfiles(
        request_id=request['request_id'],
        charging_limit_source=ChargingLimitSourceEnumType.ems,
        evse_id=EVSE_ID,
        # The profile is the ChargingStationExternalConstraints one of step 3, whatever purpose the request named
        # (step 1 has no tool validation); its id and stackLevel match the request (K09.FR.04-06).
        charging_profile=[reported_charging_profile({key: value for key, value in request['charging_profile'].items()
                                                     if key != 'charging_profile_purpose'},
                                                    profile_id=EXTERNAL_CONSTRAINTS_PROFILE_ID,
                                                    purpose='ChargingStationExternalConstraints', amperes=16)],
    ))

    await cp.stop_when_quiet(start_task)
    await ws.close()
