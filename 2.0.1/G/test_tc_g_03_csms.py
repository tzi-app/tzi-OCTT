"""
Test case name      Change Availability EVSE - Operative to inoperative
Test case Id        TC_G_03_CSMS
Use case Id(s)      G03
Requirement(s)      N/a
System under test   CSMS

Description         This test case covers how the CSMS requests the Charging Station to change the availability of one
                    of the EVSEs from Operative to Inoperative. An EVSE is considered Operative in any status other than
                    Faulted and Unavailable.
Purpose             To verify if the CSMS is able to perform the change availability mechanism as described at the OCPP
                    specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Execute Reusable State Unavailable for <Configured evseId>

Tool validations
N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS             - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1         - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT              - the CA certificate that verifies the CSMS's server certificate, at a wss:// address
                               (default certs/ca.pem)
    CP201_SP1                - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD   - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_EVSE_ID       - <Configured evseId>: the EVSE of the Reusable State Unavailable, whose Manual Action
                               (trigger API: call/ChangeAvailability) asks the CSMS to set it Inoperative (default 1)
    CONFIGURED_CONNECTOR_ID  - the connector of the EVSE, which the state reports Unavailable (default 1)
"""

import asyncio
import logging
import os

import pytest

from reusable_states.unavailable import unavailable
from tzi_charge_point import CONFIGURED_EVSE_ID, TziChargePoint
from utils import get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_g_03(connection):
    """Change Availability EVSE - Operative to inoperative."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # 1. Execute Reusable State Unavailable for <Configured evseId>: the Manual Action, the ChangeAvailabilityRequest
    #    (its tool validations: operationalStatus Inoperative, evse <Configured evseId>, connectorId omitted), the
    #    ChangeAvailabilityResponse Accepted and the Unavailable notifications of the EVSE's connector
    await unavailable(cp, evse_id=CONFIGURED_EVSE_ID)

    await cp.stop_when_quiet(start_task)
