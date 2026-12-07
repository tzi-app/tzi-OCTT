"""
Test case name      Set Charging Profile - TxProfile without ongoing transaction on the specified EVSE
Test case Id        TC_K_02_CSMS
Use case Id(s)      K01
Requirement(s)      N/a
System under test   CSMS

Description         To enable the CSMS to influence the charging power or current drawn from a specific EVSE or the
                    entire Charging Station over a period of time. The CSMS sends a SetChargingProfileRequest to the
                    Charging Station to influence the power or current drawn by EVs. The CSMS calculates a
                    ChargingSchedule to stay within certain limits, which MAY be imposed by any external system.
Purpose             To verify if the CSMS is able to send a TxProfile and read the charger’s feedback while no
                    transaction is ongoing for a specific EVSE as described at the OCPP specification.
Prerequisite(s)     If the CSMS supports sending a TxProfile while there is no transaction ongoing.

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest
   - chargingProfile.id <Configured chargingProfileId>
2. The Test System responds with a SetChargingProfileResponse with status Rejected

Tool validations
* Step 1:
    Message SetChargingProfileRequest
    - evseId <Configured evseId> AND
    - chargingProfile.chargingProfilePurpose TxProfile AND
    - chargingProfile.stackLevel <Configured stackLevel> AND
    - chargingProfile.chargingProfileKind Relative AND
    - chargingProfile.chargingSchedule.startSchedule must be omitted AND
    - chargingProfile.chargingSchedule.chargingRateUnit <Configured chargingRateUnit> AND
    - chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0 AND
    - chargingProfile.chargingSchedule.chargingSchedulePeriod.limit 7.0 or 7000.0 AND
    - chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> where
      <Configured numberPhases> not 3 OR
    - chargingProfile.chargingSchedule.chargingSchedulePeriod.numberPhases <Configured numberPhases> or <omit> where
      <Configured numberPhases> 3

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the CSMS's server certificate is verified against, at a
                                     wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID             - <Configured evseId> (default 1)
    CONFIGURED_CHARGING_PROFILE_ID - <Configured chargingProfileId> (default 1)
    CONFIGURED_STACK_LEVEL         - <Configured stackLevel> (default 0)
    CONFIGURED_CHARGING_RATE_UNIT  - <Configured chargingRateUnit> (default A)
    CONFIGURED_NUMBER_PHASES       - <Configured numberPhases> (default 3)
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
from utils import build_default_ssl_context, connect_station, generate_transaction_id, get_basic_auth_headers
from utils import station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


@pytest.mark.asyncio
async def test_tc_k_02():
    """Set Charging Profile - TxProfile without ongoing transaction."""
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
    # 2. The Test System responds with a SetChargingProfileResponse with status Rejected: no transaction is ongoing
    #    on the EVSE (K01.FR.09)
    cp._set_charging_profile_response_status = 'Rejected'
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        # K01.FR.03: a TxProfile carries a transactionId. No transaction is ongoing, so it is the id of a transaction
        # that the station does not have (K01.FR.33: the station rejects it).
        'chargingProfile': charging_profile('TxProfile', 'Relative', 7, duration=False,
                                            transactionId=generate_transaction_id()),
    }))
    request = cp._set_charging_profile_data
    profile = request['charging_profile']

    # Tool validations step 1: evseId <Configured evseId>, chargingProfilePurpose TxProfile, stackLevel <Configured
    # stackLevel>, chargingProfileKind Relative, and the chargingProfile.id of step 1 (with the general tool rules)
    validate_profile(request, evse_id=EVSE_ID, purpose='TxProfile', kind='Relative', profile_id=CHARGING_PROFILE_ID)
    # The chargingSchedule (one: K01.FR.34): startSchedule omitted, chargingRateUnit <Configured chargingRateUnit>,
    # chargingSchedulePeriod.startPeriod 0, limit 7.0 or 7000.0, numberPhases <Configured numberPhases> (or omitted
    # where <Configured numberPhases> is 3)
    assert len(profile['charging_schedule']) == 1, \
        f"Expected one chargingSchedule (K01.FR.34), got {len(profile['charging_schedule'])}"
    validate_schedule(profile['charging_schedule'][0], amperes=7, start_schedule=False)

    await cp.stop_when_quiet(start_task)
    await ws.close()
