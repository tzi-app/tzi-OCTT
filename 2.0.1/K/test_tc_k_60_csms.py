"""
Test case name      Set Charging Profile - TxProfile with ongoing transaction on the specified EVSE
Test case Id        TC_K_60_CSMS
Use case Id(s)      K01
Requirement(s)      K01.FR.03, K01.FR.31
System under test   CSMS

Requirement Details:
    K01.FR.03: The CSMS SHALL include the transactionId in the SetChargingProfileRequest when setting a TxProfile.
    K01.FR.31: The startPeriod of the first chargingSchedulePeriod in a chargingSchedule SHALL always be 0.

Description         The CSMS sets a TxProfile on a specific EVSE for a currently ongoing transaction.
Purpose             To verify if the CSMS is able to exchange messages to set a TxProfile on a specific EVSE for a
                    currently ongoing transaction.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The CSMS sends a SetChargingProfileRequest
2. The Test System responds with a SetChargingProfileResponse
   With status is Accepted

Tool validations
* Step 1:
    (Message: SetChargingProfileRequest)
    chargingProfile.chargingProfilePurpose is TxProfile AND
    chargingProfile.evseId is <Configured evseId> AND
    chargingProfile.transactionId <Generated transactionId> AND
    chargingProfile.chargingProfileKind is Relative OR Absolute
    If chargingProfileKind is Relative then chargingSchedule.startSchedule must be omitted.
    If chargingProfileKind is Absolute then chargingSchedule.startSchedule must NOT be omitted.

    The received Charging Profile must comply with the requirements defined at part 2 specification.

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the CSMS's server certificate is verified against, at a
                                     wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                 - <Configured valid_idtoken_idtoken> of Authorized (default AABBCC01)
    VALID_ID_TOKEN_TYPE            - <Configured valid_idtoken_type> of Authorized (default ISO14443)
    CONFIGURED_EVSE_ID             - <Configured evseId> (default 1)
    CONFIGURED_CONNECTOR_ID        - <Configured connectorId> of Authorized and EnergyTransferStarted (default 1)
    CONFIGURED_CHARGING_PROFILE_ID - the id of the charging profile that the CSMS is asked for (default 1)
    CONFIGURED_STACK_LEVEL         - the stackLevel of the charging profile that the CSMS is asked for (default 0)
    CONFIGURED_CHARGING_RATE_UNIT  - the chargingRateUnit of the charging profile that the CSMS is asked for (default A)
    CONFIGURED_NUMBER_PHASES       - the numberPhases of the charging profile that the CSMS is asked for (default 3)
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
from smart_charging import charging_profile, validate_part_2_requirements, validate_profile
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
async def test_tc_k_60():
    """Set Charging Profile - TxProfile with ongoing transaction on the specified EVSE."""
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

    # 1. The CSMS sends a SetChargingProfileRequest: a TxProfile for the ongoing transaction (K01.FR.03)
    # 2. The Test System responds with a SetChargingProfileResponse With status is Accepted
    await cp.wait_for_request(cp._received_set_charging_profile, send_call(cp_id, 'SetChargingProfile', {
        'evseId': EVSE_ID,
        'chargingProfile': charging_profile('TxProfile', 'Relative', 7, duration=False, transactionId=transaction_id),
    }))
    request = cp._set_charging_profile_data

    # Tool validations step 1: chargingProfilePurpose is TxProfile, evseId is <Configured evseId> (the evseId of the
    # SetChargingProfileRequest: a ChargingProfileType has none), transactionId <Generated transactionId>,
    # chargingProfileKind is Relative OR Absolute
    validate_profile(request, evse_id=EVSE_ID, purpose='TxProfile', kind=('Relative', 'Absolute'),
                     transaction_id=transaction_id, stack_level=None)
    # startSchedule omitted if Relative, NOT omitted if Absolute; and the received Charging Profile must comply with
    # the requirements defined at part 2 specification (with the general tool rules)
    validate_part_2_requirements(request['charging_profile'], evse_id=request['evse_id'])

    await cp.stop_when_quiet(start_task)
    await ws.close()
