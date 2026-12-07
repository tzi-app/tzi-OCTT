"""
Test case name      Cold Boot Charging Station - Accepted
Test case Id        TC_B_01_CSMS
Use case Id(s)      B01
Requirement(s)      B01.FR.02
System under test   CSMS

Requirement Details:
    B01.FR.02: The CSMS SHALL respond to indicate whether it will accept the Charging Station.
        Precondition: B01.FR.01 The CSMS has received BootNotificationRequest from the Charging Station.

Description         The booting mechanism allows a Charging Station to provide some general information about the
                    Charging Station to the CSMS on startup AND it allows the Charging Station to request whether it
                    is allowed to start sending other OCPP messages.
Purpose             To verify whether the CSMS is able to accept the communications of a registered Charging Station.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State Booted

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1            - the address of the CSMS for security profile 1, the station's profile
                                  (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                 - the CA certificate that the station verifies the CSMS's server certificate with, at a
                                  wss:// address (default certs/ca.pem)
    CP201_SP1                   - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD      - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_NUMBER_OF_EVSES  - the EVSEs whose connector Booted reports: 1 to this number (default 1)
    CONFIGURED_CONNECTOR_ID     - the connector of each EVSE (default 1)
"""

import asyncio
import os

import pytest

from reusable_states.booted import booted
from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, validate_schema

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_01(connection):
    """Cold Boot Charging Station - Accepted: Execute Reusable State Booted."""
    assert connection.open

    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State Booted: BootNotificationRequest with reason PowerUp, the BootNotificationResponse with
    #    status Accepted (the state's tool validation), and all connectors reported Available
    boot_response = await booted(cp)
    # All messages shall comply with the OCPP 2.0.1 schemas (Part 6, Conventions)
    assert validate_schema(data=boot_response, schema_file_name='BootNotificationResponse.json')

    await cp.stop_when_quiet(start_task)
