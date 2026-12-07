"""
Test case name      Set new NetworkConnectionProfile - Accepted
Test case Id        TC_B_42_CSMS
Use case Id(s)      B09
Requirement(s)      B09.FR.01
System under test   CSMS

Requirement Details:
    B09.FR.01: The Charging Station SHALL validate the content, store the new data and if successful, respond by sending a SetNetworkProfileResponse message, with status Accepted
        Precondition: On receipt of the SetNetworkProfileRequest

Description         The CSMS updates the connection details on the Charging Station. For instance in preparation of a
                    migration to a new CSMS.
Purpose             To verify if the CSMS is able to set a new network connection profile at one of the by the Charging
                    Station defined configuration slots.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The CSMS sends a SetNetworkProfileRequest
2. The Test System responds with a SetNetworkProfileResponse
   With status Accepted

Tool validations
* Step 1:
    Message SetNetworkProfileRequest
    - configurationSlot is <Configured configurationSlot>
    - connectionData.messageTimeout <Configured messageTimeout>
    - connectionData.ocppCsmsUrl <Configured ocppCsmsUrl>
    - connectionData.ocppInterface <Configured ocppInterface>
    - connectionData.ocppTransport JSON
    - connectionData.ocppVersion OCPP20
    - connectionData.securityProfile <Configured securityProfile>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                   - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1               - the address of the CSMS for security profile 1, the station's profile, and
                                     <Configured ocppCsmsUrl> when CONFIGURED_SECURITY_PROFILE is 1
                                     (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                    - the CA certificate that the station verifies the CSMS's server certificate with, at
                                     a wss:// address (default certs/ca.pem)
    CP201_SP1                      - the station's identity. The trigger API (call/SetNetworkProfile) makes the CSMS
                                     send the SetNetworkProfileRequest of step 1, with the values of the settings below
                                     (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD         - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_CONFIGURATION_SLOT  - <Configured configurationSlot> (default 1)
    CONFIGURED_MESSAGE_TIMEOUT     - <Configured messageTimeout> (default 30)
    CONFIGURED_OCPP_INTERFACE      - <Configured ocppInterface> (default Wired0)
    CONFIGURED_SECURITY_PROFILE    - <Configured securityProfile>. <Configured ocppCsmsUrl> is the address of the CSMS
                                     for this security profile (default 2)
    CSMS_ADDRESS_SP2               - <Configured ocppCsmsUrl> when CONFIGURED_SECURITY_PROFILE is 2
                                     (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP3               - <Configured ocppCsmsUrl> when CONFIGURED_SECURITY_PROFILE is 3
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
CONFIGURED_OCPP_CSMS_URL = csms_address(CONFIGURED_SECURITY_PROFILE)


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_42(connection):
    """Set new NetworkConnectionProfile - Accepted: the CSMS sets a network connection profile."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    cp._set_network_profile_response_status = SetNetworkProfileStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a SetNetworkProfileRequest
    # 2. The Test System responds with a SetNetworkProfileResponse With status Accepted
    await cp.wait_for_request(cp._received_set_network_profile, send_call(BASIC_AUTH_CP, "SetNetworkProfile", {
        "configurationSlot": CONFIGURED_CONFIGURATION_SLOT,
        "connectionData": {
            "messageTimeout": CONFIGURED_MESSAGE_TIMEOUT,
            "ocppCsmsUrl": CONFIGURED_OCPP_CSMS_URL,
            "ocppInterface": CONFIGURED_OCPP_INTERFACE,
            "ocppTransport": "JSON",
            "ocppVersion": "OCPP20",
            "securityProfile": CONFIGURED_SECURITY_PROFILE,
        },
    }))

    # Tool validations step 1: configurationSlot <Configured configurationSlot>, connectionData.messageTimeout
    # <Configured messageTimeout>, ocppCsmsUrl <Configured ocppCsmsUrl>, ocppInterface <Configured ocppInterface>,
    # ocppTransport JSON, ocppVersion OCPP20, securityProfile <Configured securityProfile>
    request = cp._set_network_profile_data
    assert request['configuration_slot'] == CONFIGURED_CONFIGURATION_SLOT, \
        f"Expected configurationSlot {CONFIGURED_CONFIGURATION_SLOT}, got {request['configuration_slot']}"
    connection_data = request['connection_data'] or {}
    expected = {
        'message_timeout': CONFIGURED_MESSAGE_TIMEOUT,
        'ocpp_csms_url': CONFIGURED_OCPP_CSMS_URL,
        'ocpp_interface': CONFIGURED_OCPP_INTERFACE,
        'ocpp_transport': 'JSON',
        'ocpp_version': 'OCPP20',
        'security_profile': CONFIGURED_SECURITY_PROFILE,
    }
    for field, value in expected.items():
        assert connection_data.get(field) == value, \
            f"Expected connectionData.{field} {value!r}, got {connection_data.get(field)!r}"
    logging.info(f"SetNetworkProfileRequest: configurationSlot {request['configuration_slot']}, connectionData "
                 f"{connection_data}")

    await cp.stop_when_quiet(start_task)
