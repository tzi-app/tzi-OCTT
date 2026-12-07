"""
Test case name      Sampled Meter Values - EventType Started - EVSE known
Test case Id        TC_J_07_CSMS
Use case Id(s)      J02
Requirement(s)      J02.FR.19
System under test   CSMS

Requirement Details:
    J02.FR.19: CSMS SHALL respond with TransactionEventResponse.
        Precondition: When CSMS receives a TransactionEventRequest

Description         The Charging Station samples the electrical meter or other sensor/transducer hardware to provide
                    information about its Meter Values. Depending on configuration settings, the Charging Station will
                    send Meter Values.
Purpose             To verify if the CSMS is able to handle a Charging Station sending start sampled Meter Values, when
                    a transaction starts.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State EVConnectedPreSession
    - The TransactionEventRequest contains the MeterValue field.
    - sampledValue.context is Transaction.Begin

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the transaction, known at its start (default 1)
    CONFIGURED_CONNECTOR_ID  - <Configured connectorId>: the connector of the transaction (default 1)
"""
import asyncio
import os

import pytest

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType,
    ConnectorStatusEnumType,
    TransactionEventEnumType,
    TriggerReasonEnumType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import generate_transaction_id, get_basic_auth_headers, now_iso

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

# The energy register (Wh) of the EVSE's meter when the transaction starts
METER_START = 12000.0


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_j_07(connection):
    """Sampled Meter Values - EventType Started - EVSE known (J02.FR.19).
    J02.FR.19: CSMS SHALL respond with TransactionEventResponse.
        Precondition: When CSMS receives a TransactionEventRequest
    """
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State EVConnectedPreSession, with the meter value:
    #    1. The Test System notifies the CSMS about the status change of the connector: StatusNotificationRequest
    #       connectorStatus is Occupied, NotifyEventRequest trigger is Delta, actualValue is Occupied, component.name is
    #       Connector, variable.name is AvailabilityState
    #    2. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.occupied)
    #    3. The Test System sends a TransactionEventRequest With triggerReason is CablePluggedIn,
    #       transactionInfo.chargingState is EVConnected, evse.id <Configured evseId>, evse.connectorId <Configured
    #       connectorId>, eventType Started (State is not Authorized). It contains the MeterValue field, with
    #       sampledValue.context Transaction.Begin: the EVSE is known at the start of the transaction, so the
    #       measurands go in the Started event (E01.FR.09).
    #    4. The CSMS responds with a TransactionEventResponse
    timestamp = now_iso()
    await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.started,
        timestamp=timestamp,
        trigger_reason=TriggerReasonEnumType.cable_plugged_in,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': generate_transaction_id(),
                          'charging_state': ChargingStateEnumType.ev_connected},
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
        meter_value=[{'timestamp': timestamp,
                      'sampled_value': [{'value': METER_START, 'context': 'Transaction.Begin'}]}],
    ))

    await cp.stop_when_quiet(start_task)
