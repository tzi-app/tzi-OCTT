"""
Test case name      EMS Control - Reset / release external charging limit - With ongoing transaction
Test case Id        TC_K_51_CSMS
Use case Id(s)      K13
Requirement(s)      N/a
System under test   CSMS

Description         A charging schedule or charging limit can be removed by an external system on the Charging Station.
                    An external control system sends a signal to release a previously imposed charging limit to a
                    Charging Station. The Charging Station notifies the CSMS about this.
Purpose             To verify if the CSMS is able to receive the notify from a charging station and respond correctly as
                    described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The Test System sends a ClearedChargingLimitRequest with
   - chargingLimitSource EMS
2. The CSMS responds with a ClearedChargingLimitResponse
3. The Test System sends a TransactionEventRequest with
   - eventType Updated
   - triggerReason ChargingRateChanged
4. The CSMS responds with a TransactionEventResponse

Tool validations
- N/a

Post scenario validations:
- N/a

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
    CONFIGURED_EVSE_ID      - <Configured evseId> of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID - <Configured connectorId> of the transaction (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201 import call
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingLimitSourceEnumType,
    ChargingStateEnumType,
    TransactionEventEnumType,
    TriggerReasonEnumType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, now_iso, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])


@pytest.mark.asyncio
async def test_tc_k_51():
    """EMS Control - Reset / release external charging limit - With ongoing transaction."""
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

    # 1. The Test System sends a ClearedChargingLimitRequest with
    #    - chargingLimitSource EMS
    # 2. The CSMS responds with a ClearedChargingLimitResponse
    response = await cp.call(call.ClearedChargingLimit(charging_limit_source=ChargingLimitSourceEnumType.ems))
    assert response is not None, "No ClearedChargingLimitResponse"

    # 3. The Test System sends a TransactionEventRequest with
    #    - eventType Updated
    #    - triggerReason ChargingRateChanged
    #    (the charging rate of the transaction changed when the limit was released: K13.FR.03)
    # 4. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonEnumType.charging_rate_changed,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateEnumType.charging},
        evse={'id': EVSE_ID, 'connector_id': CONNECTOR_ID},
    ))
    assert response is not None, "No TransactionEventResponse"

    await cp.stop_when_quiet(start_task)
    await ws.close()
