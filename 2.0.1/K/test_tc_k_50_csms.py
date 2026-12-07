"""
Test case name      EMS Control - Reset / release external charging limit - Without ongoing transaction
Test case Id        TC_K_50_CSMS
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
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a ClearedChargingLimitRequest with
   - chargingLimitSource EMS
2. The CSMS responds with a ClearedChargingLimitResponse

Tool validations
- N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS           - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1       - the address of the CSMS for security profile 1, the station's profile
                             (default empty: CSMS_ADDRESS)
    TLS_CA_CERT            - the CA certificate that the CSMS's server certificate is verified against, at a wss://
                             address (default certs/ca.pem)
    CP201_SP1              - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD - the station's Basic Auth password (default test1234test1234)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201 import call
from ocpp.v201.enums import ChargingLimitSourceEnumType

from tzi_charge_point import TziChargePoint
from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_k_50():
    """EMS Control - Reset / release external charging limit - Without ongoing transaction."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(uri=uri, subprotocols=['ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    # 1. The Test System sends a ClearedChargingLimitRequest with
    #    - chargingLimitSource EMS
    # 2. The CSMS responds with a ClearedChargingLimitResponse
    response = await cp.call(call.ClearedChargingLimit(charging_limit_source=ChargingLimitSourceEnumType.ems))
    assert response is not None, "No ClearedChargingLimitResponse"

    await cp.stop_when_quiet(start_task)
    await ws.close()
