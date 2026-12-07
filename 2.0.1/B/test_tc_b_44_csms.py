"""
Test case name      Set new NetworkConnectionProfile - Failed
Test case Id        TC_B_44_CSMS
Use case Id(s)      B09
Requirement(s)      B09.FR.03
System under test   CSMS

Requirement Details:
    B09.FR.03: The Charging Station SHALL respond by sending a SetNetworkProfileResponse message, with status Failed
        Precondition: If setting a valid NetworkConnectionProfile in a SetNetworkProfileRequest fails.

Description         The CSMS updates the connection details on the Charging Station. For instance in preparation of a
                    migration to a new CSMS.
Purpose             To verify if the CSMS is able to handle a Charging Station responding with status Failed, when
                    setting a new network connection profile at one of the by the Charging Station defined
                    configuration slots.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetNetworkProfileRequest
2. The Test System responds with a SetNetworkProfileResponse
   With status Failed

Tool validations
N/a

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile, and the
                                     ocppCsmsUrl of the profile when CONFIGURED_SECURITY_PROFILE is 1
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the station verifies the CSMS's server certificate with, at
                                     a wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity. The trigger API (call/SetNetworkProfile) makes the CSMS
                                     send the SetNetworkProfileRequest of step 1, with the profile of TC_B_42: the
                                     values of the settings below (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_CONFIGURATION_SLOT  - the configurationSlot of the profile (default 1)
    CONFIGURED_MESSAGE_TIMEOUT     - its connectionData.messageTimeout (default 30)
    CONFIGURED_OCPP_INTERFACE      - its connectionData.ocppInterface (default Wired0)
    CONFIGURED_SECURITY_PROFILE    - its connectionData.securityProfile. Its ocppCsmsUrl is the address of the CSMS for
                                     this security profile (default 2)
    CSMS_ADDRESS_SP2               - the ocppCsmsUrl of the profile when CONFIGURED_SECURITY_PROFILE is 2
                                     (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP3               - the ocppCsmsUrl of the profile when CONFIGURED_SECURITY_PROFILE is 3
                                     (default empty: CSMS_ADDRESS)
"""

import asyncio
import logging
import os

import pytest
from ocpp.v201.enums import SetNetworkProfileStatusEnumType

from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import csms_address, get_basic_auth_headers

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONFIGURED_CONFIGURATION_SLOT = int(os.environ['CONFIGURED_CONFIGURATION_SLOT'])
CONFIGURED_MESSAGE_TIMEOUT = int(os.environ['CONFIGURED_MESSAGE_TIMEOUT'])
CONFIGURED_OCPP_INTERFACE = os.environ['CONFIGURED_OCPP_INTERFACE']
CONFIGURED_SECURITY_PROFILE = int(os.environ['CONFIGURED_SECURITY_PROFILE'])


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_44(connection):
    """Set new NetworkConnectionProfile - Failed: the station answers the SetNetworkProfileRequest with status
    Failed."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._set_network_profile_response_status = SetNetworkProfileStatusEnumType.failed
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a SetNetworkProfileRequest
    # 2. The Test System responds with a SetNetworkProfileResponse With status Failed
    await cp.wait_for_request(cp._received_set_network_profile, send_call(BASIC_AUTH_CP, "SetNetworkProfile", {
        "configurationSlot": CONFIGURED_CONFIGURATION_SLOT,
        "connectionData": {
            "messageTimeout": CONFIGURED_MESSAGE_TIMEOUT,
            "ocppCsmsUrl": csms_address(CONFIGURED_SECURITY_PROFILE),
            "ocppInterface": CONFIGURED_OCPP_INTERFACE,
            "ocppTransport": "JSON",
            "ocppVersion": "OCPP20",
            "securityProfile": CONFIGURED_SECURITY_PROFILE,
        },
    }))
    logging.info(f"SetNetworkProfileRequest answered with status Failed: {cp._set_network_profile_data}")

    await cp.stop_when_quiet(start_task)
