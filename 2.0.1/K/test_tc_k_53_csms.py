"""
Test case name      Charging with load leveling based on High Level Communication - Success
Test case Id        TC_K_53_CSMS
Use case Id(s)      K15
Requirement(s)      K15.FR.02,K15.FR.03,K15.FR.05,K15.FR.07,K15.FR.11
System under test   CSMS

Requirement Details:
    K15.FR.02: In response to a NotifyEVChargingNeedsRequest the CSMS SHALL send a NotifyEVChargingNeedsResponse.
        Precondition: K15.FR.01
    K15.FR.03: If the CSMS is able to provide a charging schedule, it SHALL indicate this by setting the status field in the NotifyEVChargingNeedsResponse to Accepted.
        Precondition: K15.FR.02
    K15.FR.05: If the CSMS is able to provide a charging schedule; but needs processing time, it SHALL indicate this by setting the status field in the NotifyEVChargingNeedsResponse to Processing.
        Precondition: K15.FR.02
    K15.FR.07: The CSMS SHALL send a SetChargingProfileRequest with chargingProfilePurpose = TxProfile and a transactionId and at most three chargingSchedule and optional salesTariff elements, that each contain no more periods than specified by maxScheduleTuples in NotifyEVChargingNeedsRequest and by device model variable SmartChargingCtrlr.PeriodsPerSchedule.
        Precondition: K15.FR.03 or K15.FR.05
    K15.FR.11: CSMS responds with NotifyEVChargingScheduleResponse with status Accepted to Charging Station.
        Precondition: K15.FR.10 AND EV charging profile is within limits of CSMS ChargingSchedule

Description         ISO15118-1 E1 AC Charging with load leveling based on High Level Communication, and E4 DC charging
                    with load leveling based on High Level Communication.
Purpose             To verify if the CSMS is able to perform load leveling when it receives the EV charging needs from
                    the Charging Station.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is Authorized
                       State is EVConnectedPreSession

Main (Test scenario)
1. Execute reusable state ISO15118SmartCharging
2. The CSMS does NOT send a SetChargingProfileRequest
Note(s):
- The CSMS must NOT initiate a renegotiate after starting the transaction, without cause. For example; a smart
  charging algorithm or an external trigger, etc.

Tool validations
- N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the CSMS's server certificate is verified against, at a wss://
                              address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN          - <Configured valid_idtoken_idtoken> of Authorized (default AABBCC01)
    VALID_ID_TOKEN_TYPE     - <Configured valid_idtoken_type> of Authorized (default ISO14443)
    CONFIGURED_EVSE_ID      - <Configured evseId> (default 1)
    CONFIGURED_CONNECTOR_ID - <Configured connectorId> (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reusable_states.authorized import authorized
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from reusable_states.iso15118_smart_charging import iso15118_smart_charging
from smart_charging import validate_general_rules
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
CSMS_NO_ACTION_WAIT = int(os.environ['CSMS_NO_ACTION_WAIT'])


@pytest.mark.asyncio
async def test_tc_k_53():
    """Charging with load leveling based on High Level Communication - Success."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # Before: State is Authorized (the transaction starts), then State is EVConnectedPreSession (an Updated event of
    # that transaction), in the order of the test case
    transaction_id = await authorized(cp, id_token_id=VALID_ID_TOKEN, id_token_type=VALID_ID_TOKEN_TYPE)
    await ev_connected_pre_session(cp, transaction_id=transaction_id)

    # 1. Execute reusable state ISO15118SmartCharging: the charging needs, the CSMS's TxProfile for the transaction,
    #    the EV's charging schedule (with the tool validations of the state), and the general tool rules for the
    #    charging profile of the CSMS
    request = await iso15118_smart_charging(cp, transaction_id)
    validate_general_rules(request['charging_profile'])

    # 2. The CSMS does NOT send a SetChargingProfileRequest: the one of ISO15118SmartCharging (its step 3) is the only
    #    one, also during the rest of the state. Note: the CSMS must NOT initiate a renegotiate after starting the
    #    transaction, without cause.
    await asyncio.sleep(CSMS_NO_ACTION_WAIT)
    position = next(i for i, sent in enumerate(cp._set_charging_profile_requests) if sent is request)
    later = len(cp._set_charging_profile_requests) - position - 1
    assert later == 0, \
        f"The CSMS sent {later} SetChargingProfileRequest(s) after the one of ISO15118SmartCharging, without cause"

    await cp.stop_when_quiet(start_task)
    await ws.close()
