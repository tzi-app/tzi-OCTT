"""
Test case name      Show EV Driver running total cost during charging - costUpdatedRequest
Test case Id        TC_I_01_CSMS
Use case Id(s)      I02
Requirement(s)      I02.FR.01
System under test   CSMS

Requirement Details:
    I02.FR.01: The CSMS SHALL send either a CostUpdatedRequest at a relevant interval/moment or return the running cost in a TransactionEventResponse. This might depend on the charging speed, running cost, etc.

Description         While a transaction is ongoing, the driver wants to know how much the running total cost is, updated
                    at a relevant interval.
Purpose             To verify if the CSMS is able to correctly send the running total cost as described in the OCPP
                    specification.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends an AuthorizeRequest with idToken.idToken <Configured valid_idtoken_idtoken>
   idToken.type <Configured valid_idtoken_type>
2. The CSMS responds with an AuthorizeResponse
3. The Test System sends a TransactionEventRequest with
   - triggerReason Authorized
   - idToken.idToken <Configured valid_idtoken_idtoken>
   - idToken.type <Configured valid_idtoken_type>
   - eventType Updated
4. The CSMS responds with a TransactionEventResponse
5. Execute Reusable State EVConnectedPreSession
6. Execute Reusable State EnergyTransferStarted
7. The Test System sends a TransactionEventRequest
   With triggerReason is MeterValuePeriodic
   eventType is Updated
   timestamp <The intervals between the timestamps of the received Meter Value messages equals the configured
   sampled Meter Values interval>.
   sampledValue.context is Sample.Periodic
   Note(s):
   - This step will be executed every <Configured sampled Meter Values interval>
   - The Test System will end the testcase after two MeterValues.
8. The CSMS responds with a TransactionEventResponse
9. The CSMS sends a CostUpdatedRequest
   Note(s):
   - This step will be executed after every TransactionEventResponse, if the message did not contain a totalCost.
10. The Test System responds with a CostUpdatedResponse

Tool validations
* Step 2:
    Message AuthorizeResponse
    - idTokenInfo.status Accepted
* Step 4:
    Message TransactionEventResponse
    - idTokenInfo.status Accepted
    - totalCost <Optional>
* Step 7:
    Message (Optional) CostUpdatedRequest
    - transactionId <Generated TransactionId>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Following the specification: step 3 is sent with eventType Started, not Updated. It is the first TransactionEventRequest
of the transaction, and the first TransactionEvent of a transaction SHALL contain "Started" (TransactionEventRequest
eventType); with TxStartPoint "EVConnected,Authorized" the authorization starts the transaction (E01.FR.03).
EVConnectedPreSession (step 5) then sends Updated, as it does in State Authorized.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the station verifies the CSMS's server certificate with, at
                                     a wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                 - <Configured valid_idtoken_idtoken> (default AABBCC01)
    VALID_ID_TOKEN_TYPE            - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID             - <Configured evseId> (default 1)
    CONFIGURED_CONNECTOR_ID        - <Configured connectorId> (default 1)
    SAMPLED_METER_VALUES_INTERVAL  - <Configured sampled Meter Values interval>, in seconds (default 1)
"""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import pytest
from ocpp.routing import on
from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    Action,
    ChargingStateEnumType as ChargingStateType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.ev_connected_pre_session import ev_connected_pre_session
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, iso_timestamp

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])
SAMPLED_METER_VALUES_INTERVAL = float(os.environ['SAMPLED_METER_VALUES_INTERVAL'])
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']

# "The Test System will end the testcase after two MeterValues."
METER_VALUES = 2


class CostStation(TziChargePoint):
    """The station, keeping every CostUpdatedRequest of the CSMS with the moment it arrived."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cost_updated_requests = []  # (event loop time, transactionId, totalCost)

    @on(Action.cost_updated)
    async def on_cost_updated(self, total_cost, transaction_id, **kwargs):
        self.cost_updated_requests.append((asyncio.get_running_loop().time(), transaction_id, total_cost))
        return await super().on_cost_updated(total_cost, transaction_id, **kwargs)


def meter_values_without_cost_update(meter_values, cost_updated_requests):
    """The numbers of the MeterValues that no CostUpdatedRequest followed. meter_values: (number, moment sent) of the
    MeterValues whose TransactionEventResponse had no totalCost, in the order sent. Each takes the first
    CostUpdatedRequest that arrived after it was sent and that no earlier one took."""
    arrivals = sorted(arrived for arrived, _, _ in cost_updated_requests)
    missing, taken = [], 0
    for number, sent in meter_values:
        while taken < len(arrivals) and arrivals[taken] <= sent:
            taken += 1
        if taken < len(arrivals):
            taken += 1
        else:
            missing.append(number)
    return missing


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [
    (BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))
], indirect=True)
async def test_tc_i_01(connection):
    """Show EV Driver running total cost during charging - costUpdatedRequest."""
    assert connection.open
    cp = CostStation(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())
    loop = asyncio.get_running_loop()

    # 1. The Test System sends an AuthorizeRequest with idToken.idToken <Configured valid_idtoken_idtoken>
    #    idToken.type <Configured valid_idtoken_type>
    # 2. The CSMS responds with an AuthorizeResponse
    # 3. The Test System sends a TransactionEventRequest with triggerReason Authorized, idToken.idToken <Configured
    #    valid_idtoken_idtoken>, idToken.type <Configured valid_idtoken_type>, eventType Updated: Started, the first
    #    event of the transaction (see the docstring)
    # 4. The CSMS responds with a TransactionEventResponse
    # These are the messages of the Authorized reusable state, which validates them as the tool validations do:
    # step 2 idTokenInfo.status Accepted, step 4 idTokenInfo.status Accepted (totalCost <Optional>).
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)

    # 5. Execute Reusable State EVConnectedPreSession (State is Authorized: eventType Updated)
    await ev_connected_pre_session(cp, transaction_id=transaction_id)

    # 6. Execute Reusable State EnergyTransferStarted (EVConnected is true: part 2)
    await energy_transfer_started(cp, transaction_id, ev_connected=True)
    charging_since, charging_since_time = datetime.now(timezone.utc), loop.time()

    # 7. The Test System sends a TransactionEventRequest With triggerReason is MeterValuePeriodic, eventType is
    #    Updated, timestamp <The intervals between the timestamps of the received Meter Value messages equals the
    #    configured sampled Meter Values interval>, sampledValue.context is Sample.Periodic
    #    Note(s): - This step will be executed every <Configured sampled Meter Values interval>
    #             - The Test System will end the testcase after two MeterValues.
    # 8. The CSMS responds with a TransactionEventResponse
    # 9. The CSMS sends a CostUpdatedRequest
    #    Note(s): - This step will be executed after every TransactionEventResponse, if the message did not contain a
    #               totalCost.
    # 10. The Test System responds with a CostUpdatedResponse
    # The MeterValues go on their schedule, every interval from the start of charging; the CostUpdatedRequests may
    # arrive in between.
    without_total_cost = []  # (number, moment sent) of the MeterValues whose response had no totalCost
    first_sent = None
    for number in range(1, METER_VALUES + 1):
        offset = number * SAMPLED_METER_VALUES_INTERVAL
        await asyncio.sleep(max(0.0, charging_since_time + offset - loop.time()))
        timestamp = iso_timestamp(charging_since + timedelta(seconds=offset))
        sent = loop.time()
        first_sent = sent if first_sent is None else first_sent
        response = await cp.send_transaction_event_request(TransactionEvent(
            event_type=TransactionEventType.updated,
            timestamp=timestamp,
            trigger_reason=TriggerReasonType.meter_value_periodic,
            seq_no=cp.next_seq_no(),
            transaction_info={'transaction_id': transaction_id, 'charging_state': ChargingStateType.charging},
            meter_value=[{
                'timestamp': timestamp,
                'sampled_value': [{'value': float(number * 1000), 'context': 'Sample.Periodic'}],
            }],
        ))
        assert response is not None, "No TransactionEventResponse"
        if response.total_cost is None:
            without_total_cost.append((number, sent))

    # Step 9 follows every TransactionEventResponse without totalCost (I02.FR.01: the CSMS sends the running cost in
    # a CostUpdatedRequest or in the TransactionEventResponse)
    deadline = loop.time() + CSMS_ACTION_TIMEOUT
    missing = meter_values_without_cost_update(without_total_cost, cp.cost_updated_requests)
    while missing and loop.time() < deadline:
        await asyncio.sleep(0.1)
        missing = meter_values_without_cost_update(without_total_cost, cp.cost_updated_requests)
    assert not missing, \
        f"The CSMS sent no CostUpdatedRequest after the TransactionEventResponse of MeterValue(s) {missing}, which " \
        f"had no totalCost, within {CSMS_ACTION_TIMEOUT} s (I02.FR.01)"

    # Tool validations "Step 7" (the CostUpdatedRequests of step 9): transactionId <Generated TransactionId>
    for arrived, cost_transaction_id, total_cost in cp.cost_updated_requests:
        if arrived > first_sent:
            assert cost_transaction_id == transaction_id, \
                f"Expected CostUpdatedRequest.transactionId {transaction_id}, got {cost_transaction_id} " \
                f"(totalCost {total_cost})"

    await cp.stop_when_quiet(start_task)
