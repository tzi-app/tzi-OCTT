"""
Test case name      Trigger message - MeterValues - All EVSE
Test case Id        TC_F_12_CSMS
Use case Id(s)      F06
Requirement(s)      F06.FR.01
System under test   CSMS

Requirement Details:
    F06.FR.01: In the TriggerMessageRequest message, the CSMS SHALL indicate which message(s) it wishes to receive.

Description         The CSMS can request a Charging Station to send Charging Station-initiated messages. In the request
                    the CSMS indicates which message it wishes to receive.
Purpose             To verify if the CSMS is able to trigger the Charging Station to send a MeterValuesRequest for all
                    EVSE, using a TriggerMessageRequest.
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
   With evseId omitted
   meterValue[0].sampledValue.context Trigger
4. The CSMS responds with a MeterValuesResponse
Note(s):
- This step will be executed for every EVSE.

Tool validations
* Step 1:
Message: TriggerMessageRequest
- requestedMessage must be MeterValues

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the MeterValuesRequests of step 3 carry the evseId of their EVSE, one request per EVSE:
evseId is required in a MeterValuesRequest (MeterValuesRequest schema: "required": ["evseId", "meterValue"]), so it
cannot be omitted.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                                  (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs of the station, 1 to this number. The test asks for the
                                  TriggerMessageRequest without evse (trigger API: call/TriggerMessage, requestedMessage
                                  MeterValues), and step 3 sends a MeterValuesRequest for each EVSE (default 1)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import MessageTriggerEnumType

from tzi_charge_point import CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_f_12():
    """Trigger message - MeterValues - All EVSE."""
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
    }))

    # Tool validation step 1: requestedMessage must be MeterValues
    assert cp._trigger_message_data == MessageTriggerEnumType.meter_values, \
        f"Expected requestedMessage=MeterValues, got {cp._trigger_message_data}"

    # 3. The Test System sends a MeterValuesRequest with meterValue[0].sampledValue.context Trigger; this step is
    #    executed for every EVSE. Following the specification, each request carries the evseId of its EVSE, which the
    #    MeterValuesRequest schema requires.
    # 4. The CSMS responds with a MeterValuesResponse
    for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1):
        meter_response = await cp.send_meter_values(
            evse_id=evse_id,
            sampled_values=[{'value': 0.0, 'context': 'Trigger'}],
        )
        assert meter_response is not None

    await cp.stop_when_quiet(start_task)
    await ws.close()
