"""
Test case name      Get Charging Profile - No EvseId
Test case Id        TC_K_31_CSMS
Use case Id(s)      K09
Requirement(s)      K09.FR.03
System under test   CSMS

Requirement Details:
    K09.FR.03: The CSMS SHALL specify in chargingProfile criteria in GetChargingProfilesRequest either: - a (list of) chargingProfileId(s) OR - one or more of the fields stackLevel, chargingLimitSource, chargingProfilePurpose.

Description         With the GetChargingProfilesRequest message the CSMS can ask a Charging Station to report all, or a
                    subset of all the install Charging Profiles from the different possible sources. This can be used
                    for some automatic smart charging control system, or for debug purposes by a CSO.
Purpose             To verify if the CSMS is able to request all charging profiles installed on a charger and read in
                    the reports as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a GetChargingProfilesRequest with
   - requestId <Received requestId>
2. The Test System responds with a GetChargingProfilesResponse with
   - status Accepted
3. The Test System sends a ReportChargingProfilesRequest with
   - requestId <Received requestId> AND
   - tbc true AND
   - evseId i
4. The CSMS responds with a ReportChargingProfilesResponse
Note(s):
- Step 3 and 4 are repeated for every evse

Tool validations
* Step 1:
    Message GetChargingProfilesRequest
    - evseId must be omitted AND
    - chargingProfile.chargingProfilePurpose <Configured chargingProfilePurpose> AND
    Note: chargingProfilePurpose is included, because the chargingProfile field is required and may not be left empty.
    - chargingProfile.stackLevel must be omitted AND
    - chargingProfile.chargingLimitSource must be omitted AND
    - chargingProfile.chargingProfileId must be omitted

Post scenario validations:
- N/a

--- Not part of the official test case ---

Following the specification: the last ReportChargingProfilesRequest has tbc false: a Charging Station sets tbc true
in all ReportChargingProfilesRequests except the last (K09.FR.02). The test case has tbc true in every one.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                        - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                    - the address of the CSMS for security profile 1, the station's profile
                                          (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                         - the CA certificate that the CSMS's server certificate is verified against, at
                                          a wss:// address (default certs/ca.pem)
    CP201_SP1                           - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD              - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES          - the EVSEs of the Charging Station: evseId i is 1 to this number (default 1)
    CONFIGURED_CHARGING_PROFILE_PURPOSE - <Configured chargingProfilePurpose> (default TxDefaultProfile)
    CONFIGURED_CHARGING_PROFILE_ID      - the id of the charging profile that the Test System reports for EVSE 1
                                          (EVSE i: CONFIGURED_CHARGING_PROFILE_ID + i - 1) (default 1)
    CONFIGURED_STACK_LEVEL              - the stackLevel of the charging profiles that the Test System reports
                                          (default 0)
    CONFIGURED_CHARGING_RATE_UNIT       - the chargingRateUnit of the charging profiles that the Test System reports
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
from ocpp.v201.enums import Action

from smart_charging import (
    CHARGING_PROFILE_ID,
    CHARGING_PROFILE_PURPOSE,
    reported_charging_profile,
    validate_get_charging_profiles,
)
from trigger import send_call
from tzi_charge_point import CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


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
async def test_tc_k_31():
    """Get Charging Profile - No EvseId."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = SmartChargingMockCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a GetChargingProfilesRequest with
    #    - requestId <Received requestId>
    # 2. The Test System responds with a GetChargingProfilesResponse with
    #    - status Accepted
    await cp.wait_for_request(cp._received_get_charging_profiles, send_call(cp_id, 'GetChargingProfiles', {
        'requestId': 1,
        'chargingProfile': {'chargingProfilePurpose': CHARGING_PROFILE_PURPOSE},
    }))
    request = cp._get_charging_profiles_data

    # Tool validations step 1: evseId must be omitted, chargingProfile.chargingProfilePurpose <Configured
    # chargingProfilePurpose>; chargingProfile.stackLevel, chargingLimitSource and chargingProfileId must be omitted
    validate_get_charging_profiles(request, purpose=CHARGING_PROFILE_PURPOSE)

    # 3. The Test System sends a ReportChargingProfilesRequest with
    #    - requestId <Received requestId> AND
    #    - tbc true AND
    #    - evseId i
    #    with the charging profile of EVSE i that matches the request (K09.FR.06); each EVSE has a profile of its own,
    #    with an id of its own
    # 4. The CSMS responds with a ReportChargingProfilesResponse
    # Note(s): - Step 3 and 4 are repeated for every evse. The last report has tbc false (K09.FR.02).
    for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1):
        await cp.call(call.ReportChargingProfiles(
            request_id=request['request_id'],
            charging_limit_source='CSO',
            evse_id=evse_id,
            charging_profile=[reported_charging_profile(request['charging_profile'],
                                                        profile_id=CHARGING_PROFILE_ID + evse_id - 1)],
            tbc=evse_id < CONFIGURED_NUMBER_OF_EVSES,
        ))

    await cp.stop_when_quiet(start_task)
    await ws.close()
