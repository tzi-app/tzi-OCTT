"""
Test case name      Clock-aligned Meter Values - Transaction ongoing
Test case Id        TC_J_02_CSMS
Use case Id(s)      J01
Requirement(s)      J01.FR.18
System under test   CSMS

Requirement Details:
    J01.FR.18: CSMS SHALL respond with MeterValuesResponse.
        Precondition: When CSMS receives a MeterValuesRequest

Description         The Charging Station samples the electrical meter or other sensor/transducer hardware to provide
                    information about its Meter Values. Depending on configuration settings, the Charging Station will
                    send Meter Values.
Purpose             To verify if the CSMS is able to handle a Charging Station sending clock-aligned Meter Values, when
                    there is an ongoing transaction.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted for <Configured evseId>

Main (Test scenario)
1. The Test System notifies the CSMS about its measured Meter Values.
    Message: MeterValuesRequest
    - timestamp <The intervals between the timestamps of the received Meter Value messages equals the configured
      clock-aligned Meter Values interval>.
    - sampledValue.context is Sample.Clock
    Message: NotifyEventRequest
    - timestamp <The intervals between the timestamps of the received Meter Value messages equals the configured
      clock-aligned Meter Values interval>.
    - trigger is Periodic
    - component.name is FiscalMetering
    Note(s):
    - This step will be executed every <Configured clock-aligned Meter Values interval>
    - This step will be executed for evseId=0 and all configured idle EVSE.
2. The CSMS responds accordingly.
3. The Test System sends a TransactionEventRequest
    With triggerReason is MeterValueClock
    eventType is Updated
    timestamp <The intervals between the timestamps of the received Meter Value messages equals the configured
    clock-aligned Meter Values interval>.
    sampledValue.context is Sample.Clock
    Note(s):
    - This step will be executed every <Configured clock-aligned Meter Values interval>
    - The Test System will end the testcase after the <Configured transaction duration> is reached.
4. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                         - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                     - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                          - the CA certificate that verifies the CSMS's server certificate, at a
                                           wss:// address (default certs/ca.pem)
    CP201_SP1                            - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD               - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                       - <Configured valid_idtoken_idtoken>: the idToken of the Authorized state,
                                           which EnergyTransferStarted executes first (default AABBCC01)
    VALID_ID_TOKEN_TYPE                  - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID                   - <Configured evseId>: the EVSE of the transaction (default 1)
    CONFIGURED_CONNECTOR_ID              - <Configured connectorId>: the connector of the transaction (default 1)
    CONFIGURED_NUMBER_OF_EVSES           - the configured EVSEs, 1 to this number: those without the transaction are the
                                           idle EVSEs of step 1 (default 1, so none)
    CLOCK_ALIGNED_METER_VALUES_INTERVAL  - <Configured clock-aligned Meter Values interval>, in seconds (default 1)
    TRANSACTION_DURATION                 - <Configured transaction duration>, in seconds: the test ends after it
                                           (default 5)
"""
import asyncio
import math
import os
from datetime import datetime, timedelta, timezone

import pytest

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import TransactionEventEnumType, TriggerReasonEnumType

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from utils import get_basic_auth_headers, iso_timestamp

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
TRANSACTION_DURATION = int(os.environ['TRANSACTION_DURATION'])
CLOCK_ALIGNED_INTERVAL = int(os.environ['CLOCK_ALIGNED_METER_VALUES_INTERVAL'])

# The energy registers (Wh) of the station's meters when the energy transfer starts: the main meter (evseId 0) and the
# meter of each EVSE; and the power (W) at which the EV charges. The registers of the main meter and of the EVSE of the
# transaction go up while it charges.
MAIN_METER_REGISTER = 25000.0
EVSE_METER_REGISTER = 12000.0
CHARGING_POWER = 7400.0


def next_clock_aligned_moment(interval):
    """The first clock-aligned moment after now: a whole multiple of `interval` seconds after midnight (UTC). The
    clock-aligned interval divides the day into "evenly spaced meter data aggregation intervals per day, starting at
    00:00:00 (midnight)" (AlignedDataInterval)."""
    now = datetime.now(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + timedelta(seconds=(math.floor((now - midnight).total_seconds() / interval) + 1) * interval)


async def sleep_until(moment):
    await asyncio.sleep(max(0.0, (moment - datetime.now(timezone.utc)).total_seconds()))


def fiscal_metering_event(cp, evse_id, value, moment):
    """The event of a clock-aligned reading of a meter's energy register, for a NotifyEventRequest: trigger Periodic,
    component FiscalMetering (on the EVSE tier for an EVSE, on the Charging Station tier for the main meter of evseId
    0), variable EnergyImportRegister. A periodic monitor built in by the manufacturer raises it (HardWiredMonitor):
    the test sets no monitor with SetVariableMonitoringRequest."""
    component = {'name': 'FiscalMetering'}
    if evse_id > 0:
        component['evse'] = {'id': evse_id}
    return {
        'event_id': cp.next_event_id(),
        'timestamp': iso_timestamp(moment),
        'trigger': 'Periodic',
        'actual_value': str(value),
        'event_notification_type': 'HardWiredMonitor',
        'component': component,
        'variable': {'name': 'EnergyImportRegister'},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_j_02(connection):
    """Clock-aligned Meter Values - Transaction ongoing (J01.FR.18).
    J01.FR.18: CSMS SHALL respond with MeterValuesResponse.
        Precondition: When CSMS receives a MeterValuesRequest
    """
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted for <Configured evseId> (EnergyTransferStarted runs Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    await energy_transfer_started(cp, transaction_id)
    charging_since = datetime.now(timezone.utc)
    end = charging_since + timedelta(seconds=TRANSACTION_DURATION)

    def register(start_value, at):
        """The energy register (Wh) of a meter that the EV charges through, at a moment: its value when the energy
        transfer started, plus what the EV has charged since."""
        return round(start_value + CHARGING_POWER * max(0.0, (at - charging_since).total_seconds()) / 3600, 1)

    idle_evse_ids = [evse_id for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1) if evse_id != CONFIGURED_EVSE_ID]
    moment = next_clock_aligned_moment(CLOCK_ALIGNED_INTERVAL)
    while True:
        await sleep_until(moment)
        timestamp = iso_timestamp(moment)

        # 1. The Test System notifies the CSMS about its measured Meter Values: a MeterValuesRequest with
        #    sampledValue.context Sample.Clock and a NotifyEventRequest with trigger Periodic, component.name
        #    FiscalMetering, both with the timestamp of the clock-aligned moment. Note(s): every <Configured
        #    clock-aligned Meter Values interval>, for evseId=0 and all configured idle EVSE.
        # 2. The CSMS responds accordingly.
        for evse_id in [0] + idle_evse_ids:
            value = register(MAIN_METER_REGISTER, moment) if evse_id == 0 else EVSE_METER_REGISTER
            await cp.send_meter_values(evse_id, sampled_values=[{'value': value, 'context': 'Sample.Clock'}],
                                       timestamp=timestamp)
            await cp.send_notify_event([fiscal_metering_event(cp, evse_id, value, moment)])

        # 3. The Test System sends a TransactionEventRequest With triggerReason is MeterValueClock, eventType is
        #    Updated, the timestamp of the clock-aligned moment, sampledValue.context is Sample.Clock: the reading of
        #    the meter of the EVSE of the transaction. Note(s): every <Configured clock-aligned Meter Values interval>.
        # 4. The CSMS responds with a TransactionEventResponse
        await cp.send_transaction_event_request(TransactionEvent(
            event_type=TransactionEventEnumType.updated,
            timestamp=timestamp,
            trigger_reason=TriggerReasonEnumType.meter_value_clock,
            seq_no=cp.next_seq_no(),
            transaction_info={'transaction_id': transaction_id},
            evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
            meter_value=[{
                'timestamp': timestamp,
                'sampled_value': [{'value': register(EVSE_METER_REGISTER, moment), 'context': 'Sample.Clock'}],
            }],
        ))

        # Note(s): The Test System will end the testcase after the <Configured transaction duration> is reached.
        moment += timedelta(seconds=CLOCK_ALIGNED_INTERVAL)
        if moment > end:
            break

    await cp.stop_when_quiet(start_task)
