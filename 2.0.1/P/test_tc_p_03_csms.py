"""
Test case name      CustomData - Receive custom data
Test case Id        TC_P_03_CSMS
Use case Id(s)      N/a
Requirement(s)      N/a
System under test   CSMS

Requirement Details:
    N/a

Description         Checks if the CSMS is able to receive custom data.
Purpose             To verify whether the CSMS is able to handle receiving custom data.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a StatusNotificationRequest with
   customData <customData>
2. The CSMS responds with a StatusNotificationResponse
3. The Test System sends a TransactionEventRequest with
   customData customData
   transactionInfo.customData <customData>
4. The CSMS responds with a TransactionEventResponse

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the test case leaves the rest of both messages open; the station sends the ones of an EV
that is plugged in. The StatusNotificationRequest of step 1 reports the connector Occupied (E02.FR.05), and the
TransactionEventRequest of step 3 starts the transaction (TxStartPoint "EVConnected,Authorized", a general
pre-condition; E01.FR.02, E02.FR.06): eventType Started, triggerReason CablePluggedIn, the evse with its connector
(E01.FR.16) and chargingState EVConnected.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the CSMS for security profile 1, the station's profile
                               (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that the station verifies the CSMS's server certificate with, at a
                               wss:// address (default certs/ca.pem)
    CP201_SP1                - the station's identity. <customData>, in both messages, is CUSTOM_DATA: a vendorId and
                               one property of its own (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID       - the EVSE of both messages (default 1)
    CONFIGURED_CONNECTOR_ID  - its connector, in both messages (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.call import StatusNotification, TransactionEvent
from ocpp.v201.enums import (
    ConnectorStatusEnumType,
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
    ChargingStateEnumType as ChargingStateType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, generate_transaction_id, now_iso, build_default_ssl_context, connect_station
from utils import station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])

# <customData>
CUSTOM_DATA = {
    'vendor_id': 'tzi.app',
    'custom_key': 'custom_value',
}


@pytest.mark.asyncio
async def test_tc_p_03():
    """CustomData - Receive custom data."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The station sends a StatusNotificationRequest with customData: an EV is plugged in, the connector is Occupied;
    # 2. the CSMS responds
    await cp.call(StatusNotification(
        timestamp=now_iso(),
        connector_status=ConnectorStatusEnumType.occupied,
        evse_id=EVSE_ID,
        connector_id=CONNECTOR_ID,
        custom_data=CUSTOM_DATA,
    ))
    logging.info("TC_P_03 steps 1-2: StatusNotificationRequest with customData")

    # 3. The station sends a TransactionEventRequest with customData and transactionInfo.customData: the transaction
    # that the EV's plugging in starts; 4. the CSMS responds
    await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.started,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.cable_plugged_in,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': generate_transaction_id(),
            'charging_state': ChargingStateType.ev_connected,
            'custom_data': CUSTOM_DATA,
        },
        evse={'id': EVSE_ID, 'connector_id': CONNECTOR_ID},
        custom_data=CUSTOM_DATA,
    ))
    logging.info("TC_P_03 steps 3-4: TransactionEventRequest with customData and transactionInfo.customData")

    logging.info("TC_P_03 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
