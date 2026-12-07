"""
Test case name      Get Charging Profile - EvseId 0
Test case Id        TC_K_29_CSMS
Use case Id(s)      K09
Requirement(s)      K09.FR.03
System under test   CSMS

Requirement Details:
    K09.FR.03: The CSMS SHALL specify in chargingProfile criteria in GetChargingProfilesRequest either: - a (list of) chargingProfileId(s) OR - one or more of the fields stackLevel, chargingLimitSource, chargingProfilePurpose.

Description         With the GetChargingProfilesRequest message the CSMS can ask a Charging Station to report all, or a
                    subset of all the install Charging Profiles from the different possible sources. This can be used
                    for some automatic smart charging control system, or for debug purposes by a CSO.
Purpose             To verify if the CSMS is able to request charging profiles installed on the charging station itself
                    and read in the reports as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     EnergyTransferStarted

Main (Test scenario)
1. The CSMS sends a GetChargingProfilesRequest with
   - evseId 0
2. The Test System responds with a GetChargingProfilesResponse with
   - status Accepted
3. The Test System sends a ReportChargingProfilesRequest with
   - requestId <Received requestId>
4. The CSMS responds with a ReportChargingProfilesResponse

Tool validations
* Step 1:
    Message GetChargingProfilesRequest
    - evseId 0 AND
    - chargingProfile.chargingProfilePurpose <Configured chargingProfilePurpose> AND
    Note: chargingProfilePurpose is included, because the chargingProfile field is required and may not be left empty.
    - chargingProfile.stackLevel must be omitted AND
    - chargingProfile.chargingLimitSource must be omitted AND
    - chargingProfile.chargingProfileId must be omitted

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                        - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                    - the address of the CSMS for security profile 1, the station's profile
                                          (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                         - the CA certificate that the CSMS's server certificate is verified against, at
                                          a wss:// address (default certs/ca.pem)
    CP201_SP1                           - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD              - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                      - <Configured valid_idtoken_idtoken> of Authorized (default AABBCC01)
    VALID_ID_TOKEN_TYPE                 - <Configured valid_idtoken_type> of Authorized (default ISO14443)
    CONFIGURED_EVSE_ID                  - <Configured evseId> of Authorized and EnergyTransferStarted (default 1)
    CONFIGURED_CONNECTOR_ID             - <Configured connectorId> of Authorized and EnergyTransferStarted (default 1)
    CONFIGURED_CHARGING_PROFILE_PURPOSE - <Configured chargingProfilePurpose> (default TxDefaultProfile)
    CONFIGURED_CHARGING_PROFILE_ID      - the id of the charging profile that the Test System reports (default 1)
    CONFIGURED_STACK_LEVEL              - the stackLevel of the charging profile that the Test System reports
                                          (default 0)
    CONFIGURED_CHARGING_RATE_UNIT       - the chargingRateUnit of the charging profile that the Test System reports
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

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from smart_charging import CHARGING_PROFILE_PURPOSE, reported_charging_profile, validate_get_charging_profiles
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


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
async def test_tc_k_29():
    """Get Charging Profile - EvseId 0."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = SmartChargingMockCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # Before: Reusable State EnergyTransferStarted. State is not Authorized: Authorized first.
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # 1. The CSMS sends a GetChargingProfilesRequest with
    #    - evseId 0
    # 2. The Test System responds with a GetChargingProfilesResponse with
    #    - status Accepted
    await cp.wait_for_request(cp._received_get_charging_profiles, send_call(cp_id, 'GetChargingProfiles', {
        'requestId': 1,
        'evseId': 0,
        'chargingProfile': {'chargingProfilePurpose': CHARGING_PROFILE_PURPOSE},
    }))
    request = cp._get_charging_profiles_data

    # Tool validations step 1: evseId 0, chargingProfile.chargingProfilePurpose <Configured chargingProfilePurpose>;
    # chargingProfile.stackLevel, chargingLimitSource and chargingProfileId must be omitted
    validate_get_charging_profiles(request, evse_id=0, purpose=CHARGING_PROFILE_PURPOSE)

    # 3. The Test System sends a ReportChargingProfilesRequest with
    #    - requestId <Received requestId>
    #    with the charging profile installed on the Charging Station itself that matches the request (K09.FR.05)
    # 4. The CSMS responds with a ReportChargingProfilesResponse
    await cp.call(call.ReportChargingProfiles(
        request_id=request['request_id'],
        charging_limit_source='CSO',
        evse_id=0,
        charging_profile=[reported_charging_profile(request['charging_profile'])],
    ))

    await cp.stop_when_quiet(start_task)
    await ws.close()
