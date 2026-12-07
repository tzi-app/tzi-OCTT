"""
Test case name      Set Charging Profile - Multiple Profiles
Test case Id        TC_K_70_CSMS
Use case Id(s)      n/a
Requirement(s)      n/a
System under test   CSMS

Description         To enable the CSMS to influence the charging power or current drawn from a specific EVSE or the
                    entire Charging Station over a period of time. The CSMS sends a SetChargingProfileRequest to the
                    Charging Station to influence the power or current drawn by EVs. The CSMS calculates a
                    ChargingSchedule to stay within certain limits, which MAY be imposed by any external system.
Purpose             To verify if the CSMS is able to set multiple Charging Profiles.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest with
   chargingProfilePurpose TxDefaultProfile
2. The Test System responds with a SetChargingProfileResponse with status Accepted
3. The CSMS sends a SetChargingProfileRequest with
   chargingProfilePurpose ChargingStationMaxProfile
4. The Test System responds with a SetChargingProfileResponse with status Accepted

Tool validations
* Step 1:
    Message SetChargingProfileRequest
    chargingProfile.chargingProfilePurpose TxDefaultProfile
    chargingProfile.chargingProfileKind is Absolute OR Recurring
    chargingProfile.chargingSchedule.startSchedule must NOT be omitted.
    If chargingProfile.chargingProfileKind is Recurring then chargingProfile.recurrencyKind must NOT be omitted.
* Step 3:
    Message SetChargingProfileRequest
    chargingProfile.id <different id from chargingProfile at step 1>
    chargingProfile.chargingProfilePurpose ChargingStationMaxProfile
    chargingProfile.chargingProfileKind is Absolute
    chargingProfile.chargingSchedule.startSchedule must NOT be omitted.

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
    VALID_ID_TOKEN                        - <Configured valid_idtoken_idtoken> of Authorized (default AABBCC01)
    VALID_ID_TOKEN_TYPE                   - <Configured valid_idtoken_type> of Authorized (default ISO14443)
    CONFIGURED_EVSE_ID                    - <Configured evseId> of Authorized and EnergyTransferStarted, and the EVSE of
                                            the TxDefaultProfile that the CSMS is asked for (default 1)
    CONFIGURED_CONNECTOR_ID               - <Configured connectorId> of Authorized and EnergyTransferStarted (default 1)
    CONFIGURED_CHARGING_PROFILE_ID        - the id of the TxDefaultProfile that the CSMS is asked for (the
                                            ChargingStationMaxProfile: CONFIGURED_CHARGING_PROFILE_ID + 1) (default 1)
    CONFIGURED_STACK_LEVEL                - the stackLevel of the charging profiles that the CSMS is asked for
                                            (default 0)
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

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from smart_charging import (
    CHARGING_PROFILE_ID,
    charging_profile,
    validate_part_2_requirements,
    validate_profile,
    validate_schedule,
)
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


@pytest.mark.asyncio
async def test_tc_k_70():
    """Set Charging Profile - Multiple Profiles."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted. State is not Authorized: Authorized first.
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)

    # 1. The CSMS sends a SetChargingProfileRequest with chargingProfilePurpose TxDefaultProfile
    # 2. The Test System responds with a SetChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxDefaultProfile', 'Absolute', 6),
    }))
    first = cp._set_charging_profile_data

    # 3. The CSMS sends a SetChargingProfileRequest with chargingProfilePurpose ChargingStationMaxProfile: another
    #    charging profile (another id), for the Charging Station (evseId 0)
    # 4. The Test System responds with a SetChargingProfileResponse with status Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': 0,
        'chargingProfile': charging_profile('ChargingStationMaxProfile', 'Absolute', 8,
                                            profile_id=CHARGING_PROFILE_ID + 1),
    }))
    second = cp._set_charging_profile_data

    # Tool validations: the received Charging Profiles must comply with the requirements defined at part 2
    # specification (with the general tool rules); among them one chargingSchedule (K01.FR.34), and recurrencyKind
    # NOT omitted when chargingProfileKind is Recurring (K01.FR.60)
    for request in (first, second):
        validate_part_2_requirements(request['charging_profile'], evse_id=request['evse_id'])
    # Step 1: chargingProfilePurpose TxDefaultProfile, chargingProfileKind is Absolute OR Recurring,
    # chargingSchedule.startSchedule must NOT be omitted
    validate_profile(first, purpose='TxDefaultProfile', kind=('Absolute', 'Recurring'), stack_level=None)
    validate_schedule(first['charging_profile']['charging_schedule'][0], start_schedule=True, charging_rate_unit=None)
    # Step 3: chargingProfile.id <different id from chargingProfile at step 1>, chargingProfilePurpose
    # ChargingStationMaxProfile, chargingProfileKind is Absolute, chargingSchedule.startSchedule must NOT be omitted
    assert second['charging_profile'].get('id') != first['charging_profile'].get('id'), \
        f"Expected a chargingProfile.id other than that of step 1, got {second['charging_profile'].get('id')} twice"
    validate_profile(second, purpose='ChargingStationMaxProfile', kind='Absolute', stack_level=None)
    validate_schedule(second['charging_profile']['charging_schedule'][0], start_schedule=True, charging_rate_unit=None)

    await cp.stop_when_quiet(start_task)
    await ws.close()
