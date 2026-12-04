"""
TC_K_60 - Set Charging Profile - TxProfile with ongoing transaction on the specified EVSE
Use case: K01 | Requirements: K01.FR.03, K01.FR.31
K01.FR.03: The CSMS SHALL include the transactionId in the SetChargingProfileRequest when setting a TxProfile. The transactionId is used to match the profile to a specific transaction.
K01.FR.31: The startPeriod of the first chargingSchedulePeriod in a chargingSchedule SHALL always be 0.
System under test: CSMS

Description:
    The CSMS sets a TxProfile on a specific EVSE for a currently ongoing transaction.

Purpose:
    To verify if the CSMS is able to exchange messages to set a TxProfile on a specific EVSE for a currently
    ongoing transaction.

Before:
    Reusable State: EnergyTransferStarted

Main:
    1. The CSMS sends a SetChargingProfileRequest
    2. The OCTT responds with a SetChargingProfileResponse with status Accepted

Tool validations:
    * Step 1: (Message: SetChargingProfileRequest)
      - chargingProfile.chargingProfilePurpose is TxProfile AND
      - chargingProfile.evseId is <Configured evseId> AND
      - chargingProfile.transactionId <Generated transactionId> AND
      - chargingProfile.chargingProfileKind is Relative OR Absolute
      If chargingProfileKind is Relative then chargingSchedule.startSchedule must be omitted.
      If chargingProfileKind is Absolute then chargingSchedule.startSchedule must NOT be omitted.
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
from ocpp.v201.enums import (
    Action,
    RegistrationStatusEnumType,
    ConnectorStatusEnumType,
    ChargingProfileStatusEnumType,
    ChargingProfilePurposeEnumType,
    ChargingProfileKindEnumType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, generate_transaction_id, now_iso, build_default_ssl_context, connect_station, finish_manual_action
from utils import station_url
from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from trigger import send_call
from datetime import datetime, timedelta, timezone

logging.basicConfig(level=logging.INFO)

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


class SmartChargingMockCP(TziChargePoint):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._received_set_charging_profile = asyncio.Event()
        self._set_charging_profile_data = None

    @on(Action.set_charging_profile)
    async def on_set_charging_profile(self, evse_id, charging_profile, **kwargs):
        logging.info(f"Received SetChargingProfileRequest: evse_id={evse_id}")
        self._set_charging_profile_data = {
            'evse_id': evse_id,
            'charging_profile': charging_profile,
        }
        self.signal_after_answer(self._received_set_charging_profile)
        return call_result.SetChargingProfile(
            status=ChargingProfileStatusEnumType.accepted
        )


@pytest.mark.asyncio
async def test_tc_k_60():
    """Set Charging Profile - TxProfile with ongoing transaction."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if CSMS_ADDRESS.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = SmartChargingMockCP(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    transaction_id = generate_transaction_id()

    boot_response = await cp.send_boot_notification()
    assert boot_response.status == RegistrationStatusEnumType.accepted

    await cp.send_status_notification(CONNECTOR_ID, ConnectorStatusEnumType.available)

    # Before: Execute Reusable State EnergyTransferStarted
    await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE,
                     transaction_id=transaction_id, evse_id=EVSE_ID, connector_id=CONNECTOR_ID)
    await energy_transfer_started(cp, evse_id=EVSE_ID, connector_id=CONNECTOR_ID,
                                  transaction_id=transaction_id)

    # Step 1-2: Wait for CSMS to send SetChargingProfileRequest
    now = datetime.now(timezone.utc)
    async def trigger_set_profile():
        await asyncio.sleep(1)
        await send_call(cp_id, "SetChargingProfile", {
            "evseId": EVSE_ID,
            "chargingProfile": {
                "id": 1,
                "stackLevel": 0,
                "chargingProfilePurpose": "TxProfile",
                "chargingProfileKind": "Relative",
                "transactionId": transaction_id,
                "chargingSchedule": [{
                    "id": 1,
                    "chargingRateUnit": "A",
                    "chargingSchedulePeriod": [{
                        "startPeriod": 0,
                        "limit": 7.0,
                    }],
                }],
            },
        })
    trigger_task = asyncio.create_task(trigger_set_profile())
    await asyncio.wait_for(
        cp._received_set_charging_profile.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )
    await finish_manual_action(trigger_task)

    assert cp._set_charging_profile_data is not None
    req_data = cp._set_charging_profile_data
    profile = req_data['charging_profile']

    def get_field(d, snake, camel):
        v = d.get(snake)
        return v if v is not None else d.get(camel)

    # chargingProfilePurpose must be TxProfile
    purpose = get_field(profile, 'charging_profile_purpose', 'chargingProfilePurpose')
    assert purpose in ('TxProfile', ChargingProfilePurposeEnumType.tx_profile), \
        f"Expected purpose=TxProfile, got {purpose}"

    # evseId must be configured evseId
    assert req_data['evse_id'] == EVSE_ID, \
        f"Expected evseId={EVSE_ID}, got {req_data['evse_id']}"

    # transactionId must be the generated transactionId
    tx_id = get_field(profile, 'transaction_id', 'transactionId')
    assert tx_id == transaction_id, \
        f"Expected transactionId={transaction_id}, got {tx_id}"

    # chargingProfileKind must be Relative or Absolute
    kind = get_field(profile, 'charging_profile_kind', 'chargingProfileKind')
    assert kind in ('Relative', 'Absolute', ChargingProfileKindEnumType.relative, ChargingProfileKindEnumType.absolute), \
        f"Expected kind=Relative or Absolute, got {kind}"

    # Conditional startSchedule validation based on chargingProfileKind
    schedules = get_field(profile, 'charging_schedule', 'chargingSchedule')
    assert schedules is not None and len(schedules) > 0, "chargingSchedule must be present"
    schedule = schedules[0] if isinstance(schedules, list) else schedules

    start_schedule = get_field(schedule, 'start_schedule', 'startSchedule')
    if kind in ('Relative', ChargingProfileKindEnumType.relative):
        assert start_schedule is None, \
            f"Expected startSchedule to be omitted for Relative kind, got {start_schedule}"
    elif kind in ('Absolute', ChargingProfileKindEnumType.absolute):
        assert start_schedule is not None, \
            "Expected startSchedule to be present for Absolute kind"

    # K01.FR.31: The startPeriod of the first chargingSchedulePeriod SHALL always be 0
    periods = get_field(schedule, 'charging_schedule_period', 'chargingSchedulePeriod')
    assert periods is not None and len(periods) > 0, "chargingSchedulePeriod must be present"
    first_period = periods[0]
    start_period = first_period.get('start_period') if first_period.get('start_period') is not None else first_period.get('startPeriod')
    assert start_period == 0, f"K01.FR.31: Expected startPeriod=0, got {start_period}"

    logging.info("TC_K_60 completed successfully")
    await cp.stop_when_quiet(start_task)
    await ws.close()
