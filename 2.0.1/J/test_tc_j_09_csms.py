"""
Test case name      Sampled Meter Values - EventType Updated
Test case Id        TC_J_09_CSMS
Use case Id(s)      J02
Requirement(s)      J02.FR.19
System under test   CSMS

Requirement Details:
    J02.FR.19: CSMS SHALL respond with TransactionEventResponse.
        Precondition: When CSMS receives a TransactionEventRequest

Description         The Charging Station samples the electrical meter or other sensor/transducer hardware to provide
                    information about its Meter Values. Depending on configuration settings, the Charging Station will
                    send Meter Values.
Purpose             To verify if the CSMS is able to handle a Charging Station sending sampled Meter Values, when there
                    is an ongoing transaction.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. The Test System sends a TransactionEventRequest
    With triggerReason is MeterValuePeriodic
    eventType is Updated
    timestamp <The intervals between the timestamps of the received Meter Value messages equals the configured sampled
    Meter Values interval>.
    sampledValue.context is Sample.Periodic
    Note(s):
    - This step will be executed every <Configured sampled Meter Values interval>
    - The Test System will end the testcase after three MeterValues.
2. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                                     (default certs/ca.pem)
    CP201_SP1                      - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                 - <Configured valid_idtoken_idtoken>: the idToken of the Authorized state, which
                                     EnergyTransferStarted executes first (default AABBCC01)
    VALID_ID_TOKEN_TYPE            - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID             - <Configured evseId>: the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID        - <Configured connectorId>: the connector of the transaction (default 1)
    SAMPLED_METER_VALUES_INTERVAL  - <Configured sampled Meter Values interval>, in seconds (default 1)
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import pytest

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import TransactionEventEnumType, TriggerReasonEnumType

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import get_basic_auth_headers, iso_timestamp

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
SAMPLED_METER_VALUES_INTERVAL = int(os.environ['SAMPLED_METER_VALUES_INTERVAL'])

# "The Test System will end the testcase after three MeterValues."
METER_VALUE_COUNT = 3

# The energy register (Wh) of the EVSE's meter when the energy transfer starts, and the power (W) at which the EV
# charges
METER_START = 12000.0
CHARGING_POWER = 7400.0


async def sleep_until(moment):
    await asyncio.sleep(max(0.0, (moment - datetime.now(timezone.utc)).total_seconds()))


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_j_09(connection):
    """Sampled Meter Values - EventType Updated (J02.FR.19).
    J02.FR.19: CSMS SHALL respond with TransactionEventResponse.
        Precondition: When CSMS receives a TransactionEventRequest
    """
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted runs Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)
    charging_since = datetime.now(timezone.utc)

    # 1. The Test System sends a TransactionEventRequest With triggerReason is MeterValuePeriodic, eventType is
    #    Updated, sampledValue.context is Sample.Periodic, the timestamps <Configured sampled Meter Values interval>
    #    apart. Note(s): every <Configured sampled Meter Values interval>, three times.
    # 2. The CSMS responds with a TransactionEventResponse
    for count in range(1, METER_VALUE_COUNT + 1):
        moment = charging_since + timedelta(seconds=count * SAMPLED_METER_VALUES_INTERVAL)
        await sleep_until(moment)
        timestamp = iso_timestamp(moment)
        register = round(METER_START + CHARGING_POWER * (moment - charging_since).total_seconds() / 3600, 1)
        await cp.send_transaction_event_request(TransactionEvent(
            event_type=TransactionEventEnumType.updated,
            timestamp=timestamp,
            trigger_reason=TriggerReasonEnumType.meter_value_periodic,
            seq_no=cp.next_seq_no(),
            transaction_info={'transaction_id': transaction_id},
            evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
            meter_value=[{'timestamp': timestamp,
                          'sampled_value': [{'value': register, 'context': 'Sample.Periodic'}]}],
        ))

    await cp.stop_when_quiet(start_task)
