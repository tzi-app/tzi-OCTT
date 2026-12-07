"""
Test case name      Clock-aligned Meter Values - No transaction ongoing
Test case Id        TC_J_01_CSMS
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
                    there is no ongoing transaction.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System notifies the CSMS about its measured Meter Values.
    Message: MeterValuesRequest
    - timestamp <The intervals between the timestamps of the received Meter Value messages equals the <Configured
      clock-aligned Meter Values interval>.
    - sampledValue.context is Sample.Clock
    Message: NotifyEventRequest
    - timestamp <The intervals between the timestamps of the received Meter Value messages equals the <Configured
      clock-aligned Meter Values interval>.
    - trigger is Periodic
    - component.name is FiscalMetering
    Note(s):
    - This step will be executed every <Configured clock-aligned Meter Values interval>
    - This step will be executed for evseId=0 and all configured EVSE.
    - The Test System will end the testcase after it has send three Meter Value messages.
2. The CSMS responds accordingly.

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
    CLOCK_ALIGNED_METER_VALUES_INTERVAL  - <Configured clock-aligned Meter Values interval>, in seconds (default 1)
    CONFIGURED_NUMBER_OF_EVSES           - the configured EVSEs, 1 to this number: step 1 is executed for evseId 0 and
                                           each of them (default 1)
"""
import asyncio
import math
import os
from datetime import datetime, timedelta, timezone

import pytest

from tzi_charge_point import CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from utils import get_basic_auth_headers, iso_timestamp

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CLOCK_ALIGNED_INTERVAL = int(os.environ['CLOCK_ALIGNED_METER_VALUES_INTERVAL'])

# "The Test System will end the testcase after it has send three Meter Value messages": three for each EVSE
METER_VALUE_COUNT = 3

# The energy registers (Wh) of the station's meters: the main meter (evseId 0) and the meter of each EVSE. No energy
# flows while there is no transaction, so they keep their value.
MAIN_METER_REGISTER = 25000.0
EVSE_METER_REGISTER = 12000.0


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
async def test_tc_j_01(connection):
    """Clock-aligned Meter Values - No transaction ongoing (J01.FR.18).
    J01.FR.18: CSMS SHALL respond with MeterValuesResponse.
        Precondition: When CSMS receives a MeterValuesRequest
    """
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System notifies the CSMS about its measured Meter Values: a MeterValuesRequest with
    #    sampledValue.context Sample.Clock and a NotifyEventRequest with trigger Periodic, component.name
    #    FiscalMetering, both with the timestamp of the clock-aligned moment. Note(s): every <Configured clock-aligned
    #    Meter Values interval>, for evseId=0 and all configured EVSE, three times.
    # 2. The CSMS responds accordingly.
    moment = next_clock_aligned_moment(CLOCK_ALIGNED_INTERVAL)
    for _ in range(METER_VALUE_COUNT):
        await sleep_until(moment)
        for evse_id in range(0, CONFIGURED_NUMBER_OF_EVSES + 1):
            value = MAIN_METER_REGISTER if evse_id == 0 else EVSE_METER_REGISTER
            await cp.send_meter_values(evse_id, sampled_values=[{'value': value, 'context': 'Sample.Clock'}],
                                       timestamp=iso_timestamp(moment))
            await cp.send_notify_event([fiscal_metering_event(cp, evse_id, value, moment)])
        moment += timedelta(seconds=CLOCK_ALIGNED_INTERVAL)

    await cp.stop_when_quiet(start_task)
