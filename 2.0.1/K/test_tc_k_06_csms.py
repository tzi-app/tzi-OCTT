"""
Test case name      Clear Charging Profile - With stackLevel/purpose combination for one profile
Test case Id        TC_K_06_CSMS
Use case Id(s)      K10
Requirement(s)      K10.FR.02
System under test   CSMS

Requirement Details:
    K10.FR.02: The CSMS SHALL either specify a chargingProfile.id OR include one or more of the fields stackLevel, evseId and chargingProfilePurpose in the ClearChargingProfileRequest to specify which Charging Profiles need to be cleared.

Description         If the CSMS wishes to clear some or all of the charging profiles that were previously sent to the
                    Charging Station, then the CSMS sends a ClearChargingProfileRequest to the Charging Station.
Purpose             To verify if the CSMS is able to request the charging station to clear a specific charging profile
                    with a stackLevel/purpose combination for a chargingProfileId as described at the OCPP
                    specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a ClearChargingProfileRequest with
   chargingProfilePurpose TxDefaultProfile AND
   evseId <Configured evseId> AND
   stackLevel <Configured stackLevel>
2. The Test System responds with a ClearChargingProfileResponse with status Accepted

Tool validations
* Step 1:
    Message ClearChargingProfileRequest
    chargingProfileCriteria.chargingProfilePurpose TxDefaultProfile AND
    chargingProfileCriteria.stackLevel <Configured stackLevel> AND
    chargingProfileCriteria.evseId <Configured evseId> AND
    chargingProfileId must be omitted.

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS           - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1       - the address of the CSMS for security profile 1, the station's profile
                             (default empty: CSMS_ADDRESS)
    TLS_CA_CERT            - the CA certificate that the CSMS's server certificate is verified against, at a wss://
                             address (default certs/ca.pem)
    CP201_SP1              - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID     - <Configured evseId> (default 1)
    CONFIGURED_STACK_LEVEL - <Configured stackLevel> (default 0)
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

from smart_charging import STACK_LEVEL
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


class SmartChargingMockCP(TziChargePoint):
    """Answers a ClearChargingProfileRequest with _clear_charging_profile_response_status (Accepted)."""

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
async def test_tc_k_06():
    """Clear Charging Profile - With stackLevel/purpose combination for one profile."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = SmartChargingMockCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a ClearChargingProfileRequest with chargingProfilePurpose TxDefaultProfile AND evseId
    #    <Configured evseId> AND stackLevel <Configured stackLevel>
    # 2. The Test System responds with a ClearChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_clear_charging_profile, send_call(cp_id, 'ClearChargingProfile', {
        'chargingProfileCriteria': {
            'chargingProfilePurpose': 'TxDefaultProfile',
            'evseId': EVSE_ID,
            'stackLevel': STACK_LEVEL,
        },
    }))
    request = cp._clear_charging_profile_data
    criteria = request['charging_profile_criteria'] or {}

    # Tool validations step 1: chargingProfileCriteria.chargingProfilePurpose TxDefaultProfile AND
    # chargingProfileCriteria.stackLevel <Configured stackLevel> AND chargingProfileCriteria.evseId <Configured evseId>
    # AND chargingProfileId must be omitted
    assert criteria.get('charging_profile_purpose') == 'TxDefaultProfile', \
        f"Expected chargingProfileCriteria.chargingProfilePurpose TxDefaultProfile, " \
        f"got {criteria.get('charging_profile_purpose')}"
    assert criteria.get('stack_level') == STACK_LEVEL, \
        f"Expected chargingProfileCriteria.stackLevel {STACK_LEVEL}, got {criteria.get('stack_level')}"
    assert criteria.get('evse_id') == EVSE_ID, \
        f"Expected chargingProfileCriteria.evseId {EVSE_ID}, got {criteria.get('evse_id')}"
    assert request['charging_profile_id'] is None, \
        f"chargingProfileId must be omitted, got {request['charging_profile_id']}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
