"""
Test case name      Trigger message - MeterValues - Specific EVSE
Test case Id        TC_F_11_CSMS
Use case Id(s)      F06
Requirement(s)      F06.FR.01,F06.FR.02
System under test   CSMS

Requirement Details:
    F06.FR.01: In the TriggerMessageRequest message, the CSMS SHALL indicate which message(s) it wishes to receive.
    F06.FR.02: The CSMS MAY indicate to which EVSE this request applies.
        Precondition: F06.FR.01. For every such requested message.

Description         The CSMS can request a Charging Station to send Charging Station-initiated messages. In the request
                    the CSMS indicates which message it wishes to receive.
Purpose             To verify if the CSMS is able to trigger the Charging Station to send a MeterValuesRequest for a
                    specific EVSE, using a TriggerMessageRequest.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a TriggerMessageRequest
2. The Test System responds with a TriggerMessageResponse
   with status Accepted
3. The Test System sends a MeterValuesRequest
   With evseId <Configured evseId>
   meterValue[0].sampledValue.context Trigger
4. The CSMS responds with a MeterValuesResponse

Tool validations
* Step 1:
Message: TriggerMessageRequest
- requestedMessage must be MeterValues
- evse.id must be <Configured evseId>

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                              (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID      - <Configured evseId>: the evse.id of the TriggerMessageRequest that the test asks for
                              (trigger API: call/TriggerMessage, requestedMessage MeterValues), which step 1 checks, and
                              the evseId of the MeterValuesRequest of step 3 (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import MessageTriggerEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
EVSE_ID = int(os.environ['CONFIGURED_EVSE_ID'])


@pytest.mark.asyncio
async def test_tc_f_11():
    """Trigger message - MeterValues - Specific EVSE."""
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

    # 1. The CSMS sends a TriggerMessageRequest
    # 2. The Test System responds with a TriggerMessageResponse with status Accepted (the default of TziChargePoint)
    await cp.wait_for_request(cp._received_trigger_message, send_call(BASIC_AUTH_CP, "TriggerMessage", {
        "requestedMessage": "MeterValues",
        "evse": {"id": EVSE_ID},
    }))

    # Tool validation step 1: requestedMessage must be MeterValues, evse.id must be <Configured evseId>
    assert cp._trigger_message_data == MessageTriggerEnumType.meter_values, \
        f"Expected requestedMessage=MeterValues, got {cp._trigger_message_data}"
    evse = cp._trigger_message_evse
    assert evse is not None, "Expected evse to be present"
    assert evse.get('id') == EVSE_ID, f"Expected evse.id={EVSE_ID}, got {evse.get('id')}"

    # 3. The Test System sends a MeterValuesRequest with evseId <Configured evseId>,
    #    meterValue[0].sampledValue.context Trigger
    # 4. The CSMS responds with a MeterValuesResponse
    meter_response = await cp.send_meter_values(
        evse_id=EVSE_ID,
        sampled_values=[{'value': 0.0, 'context': 'Trigger'}],
    )
    assert meter_response is not None

    await cp.stop_when_quiet(start_task)
    await ws.close()
