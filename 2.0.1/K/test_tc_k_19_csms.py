"""
Test case name      Set Charging Profile - ChargingProfileKind is Recurring
Test case Id        TC_K_19_CSMS
Use case Id(s)      K01
Requirement(s)      N/a
System under test   CSMS

Description         To enable the CSMS to influence the charging power or current drawn from a specific EVSE or the
                    entire Charging Station over a period of time. The CSMS sends a SetChargingProfileRequest to the
                    Charging Station to influence the power or current drawn by EVs. The CSMS calculates a
                    ChargingSchedule to stay within certain limits, which MAY be imposed by any external system.
Purpose             To verify if the CSMS is able to send a Profile with a recurrencyKind specified as described at the
                    OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest
2. The Test System responds with a SetChargingProfileResponse with
   - status Accepted

Tool validations
* Step 1:
    Message SetChargingProfileRequest
    - evseId <Configured evseId> AND
    - chargingProfile.stackLevel <Configured stackLevel> AND
    - chargingProfile.chargingProfilePurpose TxDefaultProfile AND
    - chargingProfile.chargingSchedule.chargingSchedulePeriod.startPeriod 0 AND
    - chargingProfile.chargingProfileKind Recurring AND
    - chargingProfile.recurrencyKind <Configured recurrencyKind>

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
    CONFIGURED_STACK_LEVEL                - <Configured stackLevel> (default 0)
    CONFIGURED_RECURRENCY_KIND            - <Configured recurrencyKind> (default Daily)
    CONFIGURED_CHARGING_PROFILE_ID        - the id of the charging profile that the CSMS is asked for (default 1)
    CONFIGURED_CHARGING_RATE_UNIT         - the chargingRateUnit of the charging profile that the CSMS is asked for
                                            (default A)
    CONFIGURED_CHARGING_SCHEDULE_DURATION - the duration of the charging schedule that the CSMS is asked for, in seconds
                                            (default 300)
    CONFIGURED_NUMBER_PHASES              - the numberPhases of the charging profile that the CSMS is asked for
                                            (default 3)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from smart_charging import RECURRENCY_KIND, charging_profile, validate_profile, validate_recurrency_kind
from trigger import send_call
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


@pytest.mark.asyncio
async def test_tc_k_19():
    """Set Charging Profile - ChargingProfileKind is Recurring."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a SetChargingProfileRequest
    # 2. The Test System responds with a SetChargingProfileResponse with
    #    - status Accepted
    # A Recurring profile has a startSchedule, the start of the recurrence (K01.FR.40). Its schedule lasts the
    # configured duration of every recurrence (K01.FR.13).
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxDefaultProfile', 'Recurring', 6, recurrencyKind=RECURRENCY_KIND),
    }))
    request = cp._set_charging_profile_data
    profile = request['charging_profile']

    # Tool validations step 1: evseId <Configured evseId>, stackLevel <Configured stackLevel>, chargingProfilePurpose
    # TxDefaultProfile, chargingProfileKind Recurring (with the general tool rules)
    validate_profile(request, evse_id=EVSE_ID, purpose='TxDefaultProfile', kind='Recurring')
    # recurrencyKind <Configured recurrencyKind>
    validate_recurrency_kind(profile, RECURRENCY_KIND)
    # chargingSchedule.chargingSchedulePeriod.startPeriod 0 (in its chargingSchedule, one: K01.FR.34)
    assert len(profile['charging_schedule']) == 1, \
        f"Expected one chargingSchedule (K01.FR.34), got {len(profile['charging_schedule'])}"
    first_period = profile['charging_schedule'][0]['charging_schedule_period'][0]
    assert first_period['start_period'] == 0, \
        f"Expected chargingSchedulePeriod.startPeriod 0, got {first_period['start_period']}"

    await cp.stop_when_quiet(start_task)
    await ws.close()
