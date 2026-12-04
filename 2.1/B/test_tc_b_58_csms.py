"""
Test case name      WebSocket Subprotocol validation
Test case Id        TC_B_58_CSMS
Use case Id(s)      Part 4 - JSON over WebSockets implementation guide
Requirement(s)      Section 3.1.2. OCPP version
System under test   CSMS

Description         OCPP-J imposes extra constraints on the WebSocket subprotocol, detailed in the following
                    section 3.1.2.

Purpose             To verify whether the CSMS is able to select a supported OCPP version, when also a
                    different unsupported version is supported by the Charging Station and relays this
                    selection via the Sec-Websocket-Protocol header.

Prerequisite(s)     N/a

Configuration State N/a

Memory State        N/a

Reusable State(s)   N/a

Test Scenario
1. The Test System disconnects the WebSocket connection and reconnects by sending a HTTP upgrade request with
   the header; Sec-WebSocket-Protocol: ocpp0.1
2. The CSMS rejects the connection attempt and does NOT upgrade the connection to a WebSocket connection.
3. The Test System disconnects the WebSocket connection and reconnects by sending a HTTP upgrade request with
   the header; Sec-WebSocket-Protocol: ocpp0.1,ocpp<Selected OCPP version>
4. The CSMS accepts the connection attempt and upgrades the connection to a WebSocket connection.

Tool validations
* Step 4:
    The authorization header of the HTTP upgrade response must contain the header Sec-Websocket-Protocol, and
    it must comply to the following:
    - The header is formatted as follows; Sec-WebSocket-Protocol: ocpp<Selected OCPP version>

Post scenario validations:
    N/a

Remarks
Section heading printed above the table: TC_B_58_CSMS: WebSocket Subprotocol negotiation

Implementation notes:
    - Step 2 follows OCPP 2.1 Part 4, 3.3 Server response, where the test case's wording differs from it: "If the
      CSMS does not agree to using one of the subprotocols offered by the client, it MUST complete the WebSocket
      handshake with a response without a Sec-WebSocket-Protocol header and then immediately close the WebSocket
      connection." The step passes when the handshake completes without a subprotocol and the CSMS then closes
      the connection within CLOSE_TIMEOUT seconds; the close code and reason are not checked, as OCPP names none.
      A CSMS that refuses the HTTP upgrade instead, as the test case words it, fails: "The OCPP specification is
      always leading" (the conventions of OCA's test case documents).
      Step 1 retries a refused connection, as a Charging Station does (CSMS_CONNECT_ATTEMPTS), so that a CSMS
      that briefly refuses a station that has just disconnected is not taken for one that refuses the
      subprotocol; a refusal on every attempt fails.
"""

import asyncio
import os

import pytest
from websockets import InvalidStatusCode

from charge_point import connect_to_csms
from utils import get_basic_auth_headers

BASIC_AUTH_CP = os.environ['CP21_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

SELECTED_OCPP_VERSION = 'ocpp2.1'
# How long the CSMS may take to close a connection that it upgraded without a subprotocol (Part 4, 3.3:
# "immediately").
CLOSE_TIMEOUT = 5


@pytest.mark.asyncio
async def test_tc_b_58():
    headers = get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD)

    # 1. The Test System sends a HTTP upgrade request with the header;
    #    Sec-WebSocket-Protocol: ocpp0.1
    # 2. The CSMS completes the handshake without a Sec-WebSocket-Protocol header and then closes the connection
    #    right away (Part 4, 3.3), where the test case words it as not upgrading the connection.
    try:
        ws = await connect_to_csms(BASIC_AUTH_CP, headers=headers, subprotocols=['ocpp0.1'])
    except InvalidStatusCode as refused:
        pytest.fail(f"The CSMS refused the HTTP upgrade (status {refused.status_code}). OCPP 2.1 Part 4, 3.3: when "
                    f"it does not agree to any subprotocol the Charging Station offers, it MUST complete the "
                    f"WebSocket handshake with a response without a Sec-WebSocket-Protocol header and then "
                    f"immediately close the connection")
    try:
        assert ws.response_headers.get('Sec-WebSocket-Protocol') is None, \
            f"The CSMS selected a subprotocol for an offer of ocpp0.1 only: " \
            f"{ws.response_headers.get('Sec-WebSocket-Protocol')}"
        try:
            await asyncio.wait_for(ws.wait_closed(), CLOSE_TIMEOUT)
        except asyncio.TimeoutError:
            pytest.fail(f"The CSMS completed the handshake without a subprotocol, but did not close the "
                        f"connection within {CLOSE_TIMEOUT} s (Part 4, 3.3: it closes it immediately)")
    finally:
        await ws.close()

    # 3. The Test System sends a HTTP upgrade request with the header;
    #    Sec-WebSocket-Protocol: ocpp0.1,ocpp<Selected OCPP version>
    # 4. The CSMS accepts the connection attempt and upgrades the connection to a WebSocket
    #    connection.
    ws = await connect_to_csms(
        BASIC_AUTH_CP, headers=headers, subprotocols=['ocpp0.1', SELECTED_OCPP_VERSION])
    try:
        assert ws.open
        # The HTTP upgrade response must contain the header
        # Sec-WebSocket-Protocol: ocpp<Selected OCPP version>
        response_subprotocol = ws.response_headers.get('Sec-WebSocket-Protocol')
        assert response_subprotocol == SELECTED_OCPP_VERSION, \
            f"Expected response header Sec-WebSocket-Protocol: {SELECTED_OCPP_VERSION}, " \
            f"got: {response_subprotocol}"
    finally:
        await ws.close()
