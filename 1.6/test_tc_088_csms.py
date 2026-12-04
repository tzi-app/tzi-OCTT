"""
Test case name      WebSocket Subprotocol negotiation
Test case Id        TC_088_CSMS
Section             3.21 Security
System under test   Central System
Reference           Page 172-173 (Table 198) of CompliancyTestTool-TestCaseDocument

Description         OCPP-J imposes extra constraints on the WebSocket subprotocol

Purpose             To verify whether the Central System is able to select OCPP 1.6 as a supported version, when also a
                    different unsupported version is supported by the Charge Point and relays this selection via the
                    Sec-Websocket-Protocol header.

Prerequisite(s)     N/a

Before (Preparations)
    Configuration State: N/a
    Memory State: N/a
    Reusable State(s): N/a

Test Scenario
    1. The Charge Point disconnects the WebSocket connection and reconnects by sending a HTTP
       upgrade request with the header;
       Sec-WebSocket-Protocol: ocpp0.1

    2. The Central System rejects the connection attempt and does NOT upgrade the connection to a
       WebSocket connection.

    3. The Charge Point disconnects the WebSocket connection and reconnects by sending a HTTP
       upgrade request with the header;
       Sec-WebSocket-Protocol: ocpp0.1,ocpp1.6

    4. The Central System accepts the connection attempt and upgrades the connection to a
       WebSocket connection.

Tool Validations
    * Step 4:
        The authorization header of the HTTP upgrade response must contain the header Sec-Websocket-Protocol,
        and it must comply to the following:
        - The header is formatted as follows; Sec-WebSocket-Protocol: ocpp1.6

    Post scenario validations: N/a

Expected result(s) / behaviour: n/a

Implementation notes:
    - Step 2 follows OCPP-J 1.6, 3.2 Server response, where the test case's wording differs from it: "If the
      Central System does not agree to using one of the subprotocols offered by the client, it MUST complete
      the WebSocket handshake with a response without a Sec-WebSocket-Protocol header and then immediately
      close the WebSocket connection." (OCPP 2.0.1 and 2.1 Part 4 say the same.) The step passes when the
      handshake completes without a subprotocol and the Central System then closes the connection within
      CLOSE_TIMEOUT seconds. A Central System that refuses the HTTP upgrade instead, as the test case words
      it, fails: "The OCPP specification is always leading" (the conventions of OCA's test case documents).
      Step 1 retries a refused connection, as a Charging Station does (CSMS_CONNECT_ATTEMPTS), so that a Central System
      that briefly refuses a station that has just disconnected is not taken for one that refuses the
      subprotocol; a refusal on every attempt fails.
"""

import asyncio
import os
import pytest
from websockets import InvalidStatusCode

from utils import create_ssl_context, get_basic_auth_headers, connect_station
from utils import station_url

BASIC_AUTH_CP = os.environ['CP16_SP1']
TEST_USER_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
# How long the Central System may take to close a connection that it upgraded without a subprotocol (OCPP-J 1.6
# 3.2: "immediately").
CLOSE_TIMEOUT = 5


@pytest.mark.asyncio
async def test_tc_088():
    ssl_ctx = create_ssl_context(
        ca_cert=os.environ.get('TLS_CA_CERT'),
        check_hostname=False,
    ) if CSMS_ADDRESS.startswith('wss://') else None

    # Step 1-2: only an unsupported subprotocol. The Central System completes the handshake without a
    # Sec-WebSocket-Protocol header and then closes the connection right away (OCPP-J 1.6, 3.2).
    try:
        ws = await connect_station(
            uri=station_url(BASIC_AUTH_CP),
            subprotocols=['ocpp0.1'],
            extra_headers=get_basic_auth_headers(BASIC_AUTH_CP, TEST_USER_PASSWORD),
            ssl=ssl_ctx,
        )
    except InvalidStatusCode as exc:
        pytest.fail(f"The Central System refused the HTTP upgrade (status {exc.status_code}). OCPP-J 1.6, 3.2: when "
                    f"it does not agree to any subprotocol the Charge Point offers, it MUST complete the WebSocket "
                    f"handshake with a response without a Sec-WebSocket-Protocol header and then immediately close "
                    f"the connection")
    assert ws.subprotocol is None, (
        f"The Central System selected subprotocol {ws.subprotocol!r}, which the Charge Point did not offer")
    try:
        await asyncio.wait_for(ws.wait_closed(), CLOSE_TIMEOUT)
    except asyncio.TimeoutError:
        pytest.fail(f"The Central System completed the handshake without a subprotocol, but did not close the "
                    f"connection within {CLOSE_TIMEOUT} s (OCPP-J 1.6, 3.2: it closes it immediately)")

    # Step 3-4: Unsupported + supported subprotocol -> accepted, selects ocpp1.6
    ws = await connect_station(
        uri=station_url(BASIC_AUTH_CP),
        subprotocols=['ocpp0.1', 'ocpp1.6'],
        extra_headers=get_basic_auth_headers(BASIC_AUTH_CP, TEST_USER_PASSWORD),
        ssl=ssl_ctx,
    )
    assert ws.open
    assert ws.subprotocol == 'ocpp1.6'
    await ws.close()
