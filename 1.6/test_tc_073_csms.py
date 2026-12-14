"""
Test case name      Update Charge Point Password for HTTP Basic Authentication
Test case Id        TC_073_CSMS
Section             3.21.1. Secure connection setup
System under test   Central System
Document ref        Table 184, page 158-159/176 (OCPP Compliancy Testing Tool - TestCaseDocument, 2025-11)
                    PDF: CompliancyTestTool-TestCaseDocument-CSMS-Section3.pdf, pages 55-56

Description         The Central System can configure a new password for HTTP Basic Authentication, the Central System can
                    send a new value for the BasicAuthPassword Configuration key.

Purpose             To check if the Central System is able to change the Basic Authentication password.

Prerequisite(s)     The Central System supports Security profile 1 and/or 2.

Before
    Configuration State(s): n/a
    Memory State(s): n/a
    Reusable State(s): n/a

Test Scenario
    Manual Action: Update the basic authentication password.

    1. The Central System sends a ChangeConfiguration.req
    2. The Charge Point responds with a ChangeConfiguration.conf

    3. The Charge Point disconnects its current connection and reconnects to the Central System
       using the provided password from step 1.

Tool Validations
    * Step 1:
        (Message: ChangeConfiguration.req)
        key is AuthorizationKey
        value contains the hex encoded representation of the basic authentication password
        the Charge Point needs to use when connecting to the Central System.
        Because it is advised to use a randomly generated binary to get maximal entropy,
        the tool only validates if the new password adheres to the OCPP password requirements:
        - The hexadecimal representation of the password has a maximum of 40 characters.
        - The length of the password must be between 16 and 20 bytes.

    * Step 2:
        (Message: ChangeConfiguration.conf)
        status is Accepted

Expected result(s) / behaviour: n/a

Implementation notes:
    - Step 3: the Charge Point connects with the password that the AuthorizationKey value represents, the bytes of
      its hexadecimal digits, as the validation of step 1 has it ("the hex encoded representation of the basic
      authentication password the Charge Point needs to use when connecting"). The Security Whitepaper stores the
      password in the AuthorizationKey, "Hexadecimal represented" (A00.FR.205).
    - The test sets the configured password again at the Central System at its end, whatever its result (trigger API
      set-basic-auth-password), so that the tests after it can connect.
"""

import asyncio
import os
import pytest

from charge_point import TziChargePoint16
from trigger import set_basic_auth_password, trigger_v16
from utils import build_default_ssl_context, get_basic_auth_headers, connect_station
from utils import station_url

BASIC_AUTH_CP = os.environ['CP16_SP1']
TEST_USER_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
ACTION_TIMEOUT = int(os.environ.get('CSMS_ACTION_TIMEOUT', '30'))


@pytest.mark.asyncio
@pytest.mark.parametrize("connection",
                         [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, TEST_USER_PASSWORD))],
                         indirect=True)
async def test_tc_073(connection):
    assert connection.open
    cp = TziChargePoint16(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    try:
        # Step 1-2: Wait for CSMS to send ChangeConfiguration.req
        trigger_task = asyncio.create_task(trigger_v16(BASIC_AUTH_CP, 'change-configuration', {
            'key': 'AuthorizationKey',
            'value': 'AABBCCDDEEFF00112233445566778899AABBCCDD',
        }))
        await asyncio.wait_for(cp._received_change_configuration.wait(), timeout=ACTION_TIMEOUT)

        # Verify the key is AuthorizationKey
        assert cp._change_configuration_key == 'AuthorizationKey'

        # Capture and validate the new password value (hex-encoded, 16-20 bytes → 32-40 hex chars)
        authorization_key = cp._change_configuration_value
        assert authorization_key is not None
        assert len(authorization_key) <= 40, f"Hex password too long: {len(authorization_key)} chars (max 40)"
        new_password = bytes.fromhex(authorization_key)  # raises ValueError if not valid hex
        assert 16 <= len(new_password) <= 20, f"Password length {len(new_password)} bytes, expected 16-20"

        # Wait for the CSMS to receive the CALLRESULT and update the stored password
        await asyncio.wait_for(trigger_task, timeout=ACTION_TIMEOUT)

        start_task.cancel()
        await connection.close()

        # Step 3: CP disconnects and reconnects with the new password, the one the AuthorizationKey represents, at
        # the address of its first connection and over TLS when that address is a wss:// one
        uri = station_url(BASIC_AUTH_CP)
        ws = await connect_station(
            uri=uri,
            subprotocols=['ocpp1.6'],
            extra_headers=get_basic_auth_headers(BASIC_AUTH_CP, new_password),
            ssl=build_default_ssl_context() if uri.startswith('wss://') else None,
        )
        assert ws.open
        await ws.close()
    finally:
        # The configured password again, whatever happened, so that the tests after this one can connect. The
        # station is offline first: a Central System may send a password to a connected station.
        start_task.cancel()
        await connection.close()
        await set_basic_auth_password(BASIC_AUTH_CP, TEST_USER_PASSWORD)
