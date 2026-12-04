"""
Test case name      WebSocket Subprotocol validation
Test case Id        TC_B_58_CSMS
Use case Id(s)      Part 4 - JSON over WebSockets implementation guide
Requirement(s)      Section 3.1.2. The exact OCPP version MUST be specified in the Sec-Websocket-Protocol field.
System under test   CSMS

Description         OCPP-J imposes extra constraints on the WebSocket subprotocol.
Purpose             To verify whether the CSMS is able to select a supported OCPP version, when also a different
                    unsupported version is supported by the Charging Station and relays this selection via the
                    Sec-Websocket-Protocol header.

Prerequisite(s)     N/a

Test Scenario
1. The OCTT reconnects with header Sec-WebSocket-Protocol: ocpp0.1
2. The CSMS rejects the connection and does NOT upgrade to WebSocket
3. The OCTT reconnects with header Sec-WebSocket-Protocol: ocpp0.1,ocpp<Selected OCPP version>
4. The CSMS accepts the connection and upgrades to WebSocket

Tool validations
* Step 4:
    HTTP upgrade response must include:
    - Sec-WebSocket-Protocol: ocpp<Selected OCPP version>

Post scenario validations:
    N/a

Implementation notes:
    - Step 2 follows OCPP 2.0.1 Part 4, 3.2 Server response, where the test case's wording differs from it:
      "If the CSMS does not agree to using one of the subprotocols offered by the client, it MUST complete the
      WebSocket handshake with a response without a Sec-WebSocket-Protocol header and then immediately close the
      WebSocket connection." The step passes when the handshake completes without a subprotocol and the CSMS
      then closes the connection within CLOSE_TIMEOUT seconds; the close code and reason are not checked, as
      OCPP names none. A CSMS that refuses the HTTP upgrade instead, as the test case words it, fails: "The OCPP
      specification is always leading" (the conventions of OCA's test case documents).
      Step 1 retries a refused connection, as a Charging Station does (CSMS_CONNECT_ATTEMPTS), so that a CSMS
      that briefly refuses a station that has just disconnected is not taken for one that refuses the
      subprotocol; a refusal on every attempt fails.
"""

import asyncio
import os

import pytest
from websockets import InvalidStatusCode

from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
# How long the CSMS may take to close a connection that it upgraded without a subprotocol (Part 4, 3.2:
# "immediately").
CLOSE_TIMEOUT = 5


@pytest.mark.asyncio
async def test_tc_b_58():
    """WebSocket Subprotocol validation: the CSMS closes a connection with no supported OCPP version and selects
    a supported one."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None

    # Step 1-2: only an unsupported subprotocol. The CSMS completes the handshake without a Sec-WebSocket-Protocol
    # header and then closes the connection right away (Part 4, 3.2).
    try:
        ws = await connect_station(
            uri=uri,
            subprotocols=['ocpp0.1'],
            extra_headers=headers,
            ssl=ssl_ctx,
        )
    except InvalidStatusCode as exc:
        pytest.fail(f"The CSMS refused the HTTP upgrade (status {exc.status_code}). OCPP 2.0.1 Part 4, 3.2: when it "
                    f"does not agree to any subprotocol the Charging Station offers, it MUST complete the WebSocket "
                    f"handshake with a response without a Sec-WebSocket-Protocol header and then immediately close "
                    f"the connection")
    assert ws.subprotocol is None, (
        f"The CSMS selected subprotocol {ws.subprotocol!r}, which the Charging Station did not offer")
    try:
        await asyncio.wait_for(ws.wait_closed(), CLOSE_TIMEOUT)
    except asyncio.TimeoutError:
        pytest.fail(f"The CSMS completed the handshake without a subprotocol, but did not close the connection "
                    f"within {CLOSE_TIMEOUT} s (Part 4, 3.2: it closes it immediately)")

    # Step 3-4: Offer unsupported + supported -> CSMS must select supported OCPP version.
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp0.1', 'ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    try:
        assert ws.open
        assert ws.subprotocol == 'ocpp2.0.1', \
            f"Expected negotiated subprotocol 'ocpp2.0.1', got: {ws.subprotocol}"

        response_subprotocol = ws.response_headers.get('Sec-WebSocket-Protocol')
        assert response_subprotocol == 'ocpp2.0.1', \
            f"Expected response header Sec-WebSocket-Protocol: ocpp2.0.1, got: {response_subprotocol}"
    finally:
        await ws.close()
