"""
Test case name      Clear Charging Profile - With chargingProfileId
Test case Id        TC_K_05_CSMS
Use case Id(s)      K10
Requirement(s)      K10.FR.02
System under test   CSMS

Requirement Details:
    K10.FR.02: The CSMS SHALL either specify a chargingProfile.id OR include one or more of the fields stackLevel, evseId and chargingProfilePurpose in the ClearChargingProfileRequest to specify which Charging Profiles need to be cleared.

Description         If the CSMS wishes to clear some or all of the charging profiles that were previously sent to the
                    Charging Station, then the CSMS sends a ClearChargingProfileRequest to the Charging Station.
Purpose             To verify if the CSMS is able to request the charging station to clear a specific charging profile
                    (not TxDefault) with only a chargingProfileId as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          CSMS sends a GetChargingProfilesRequest
                       Test System responds with a GetChargingProfilesResponse with status Accepted
                       Test System sends a ReportChargingProfilesRequest
                       CSMS responds with a ReportChargingProfilesResponse
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a ClearChargingProfileRequest with
   chargingProfileId <Generated chargingProfileId> AND
   chargingProfileCriteria omit
2. The Test System responds with a ClearChargingProfileResponse with status Accepted

Tool validations
* Step 1:
    Message ClearChargingProfileRequest
    chargingProfileId <Generated chargingProfileId> AND
    chargingProfileCriteria omit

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
    CONFIGURED_STACK_LEVEL        - the stackLevel of the charging profile that the Test System reports in the Memory
                                    State (default 0)
    CONFIGURED_CHARGING_RATE_UNIT - the chargingRateUnit of the charging profile that the Test System reports in the
                                    Memory State (default A)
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
from ocpp.v201.enums import Action

from smart_charging import reported_charging_profile
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# <Generated chargingProfileId>: the id of the charging profile that the Test System reports in the Memory State
GENERATED_CHARGING_PROFILE_ID = 100


class SmartChargingMockCP(TziChargePoint):
    """Answers GetChargingProfilesRequest and ClearChargingProfileRequest with status Accepted."""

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

    @on(Action.clear_charging_profile)
    async def on_clear_charging_profile(self, charging_profile_id=None, charging_profile_criteria=None, **kwargs):
        logging.info(f"Received ClearChargingProfileRequest: charging_profile_id={charging_profile_id}, "
                     f"charging_profile_criteria={charging_profile_criteria}")
        self._clear_charging_profile_data = {
            'charging_profile_id': charging_profile_id,
            'charging_profile_criteria': charging_profile_criteria,
        }
        self.signal_after_answer(self._received_clear_charging_profile)
        return call_result.ClearChargingProfile(status=self._clear_charging_profile_response_status)


@pytest.mark.asyncio
async def test_tc_k_05():
    """Clear Charging Profile - With chargingProfileId."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = SmartChargingMockCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # Memory State: CSMS sends a GetChargingProfilesRequest; Test System responds with a GetChargingProfilesResponse
    # with status Accepted. The charging profile to clear is not a TxDefaultProfile (Purpose): the station's
    # ChargingStationMaxProfile, which is installed on the Charging Station itself (evseId 0).
    await cp.wait_for_request(cp._received_get_charging_profiles, send_call(cp_id, 'GetChargingProfiles', {
        'requestId': 1,
        'evseId': 0,
        'chargingProfile': {'chargingProfilePurpose': 'ChargingStationMaxProfile'},
    }))
    get_request = cp._get_charging_profiles_data
    # Test System sends a ReportChargingProfilesRequest (with the requestId of the request: K09.FR.01, and the
    # charging profile that matches it: K09.FR.05); CSMS responds with a ReportChargingProfilesResponse
    await cp.call(call.ReportChargingProfiles(
        request_id=get_request['request_id'],
        charging_limit_source='CSO',
        evse_id=0,
        charging_profile=[reported_charging_profile(get_request['charging_profile'],
                                                    profile_id=GENERATED_CHARGING_PROFILE_ID)],
    ))

    # 1. The CSMS sends a ClearChargingProfileRequest with chargingProfileId <Generated chargingProfileId> AND
    #    chargingProfileCriteria omit
    # 2. The Test System responds with a ClearChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_clear_charging_profile, send_call(cp_id, 'ClearChargingProfile', {
        'chargingProfileId': GENERATED_CHARGING_PROFILE_ID,
    }))
    request = cp._clear_charging_profile_data

    # Tool validations step 1: chargingProfileId <Generated chargingProfileId> AND chargingProfileCriteria omit
    assert request['charging_profile_id'] == GENERATED_CHARGING_PROFILE_ID, \
        f"Expected chargingProfileId {GENERATED_CHARGING_PROFILE_ID}, got {request['charging_profile_id']}"
    assert request['charging_profile_criteria'] is None, \
        f"chargingProfileCriteria must be omitted, got {request['charging_profile_criteria']}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
