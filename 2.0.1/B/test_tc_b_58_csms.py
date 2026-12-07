"""
Test case name      WebSocket Subprotocol validation
Test case Id        TC_B_58_CSMS
Use case Id(s)      Part 4 - JSON over WebSockets implementation guide
Requirement(s)      Section 3.1.2. OCPP version
System under test   CSMS

Description         OCPP-J imposes extra constraints on the WebSocket subprotocol, detailed in the following section
                    3.1.2.
Purpose             To verify whether the CSMS is able to select a supported OCPP version, when also a different
                    unsupported version is supported by the Charging Station and relays this selection via the
                    Sec-Websocket-Protocol header.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System disconnects the WebSocket connection and reconnects by sending a HTTP upgrade request with the
   header; Sec-WebSocket-Protocol: ocpp0.1
2. The CSMS rejects the connection attempt and does NOT upgrade the connection to a WebSocket connection.
3. The Test System disconnects the WebSocket connection and reconnects by sending a HTTP upgrade request with the
   header; Sec-WebSocket-Protocol: ocpp0.1,ocpp<Selected OCPP version>
4. The CSMS accepts the connection attempt and upgrades the connection to a WebSocket connection.

Tool validations
* Step 4:
    The authorization header of the HTTP upgrade response must contain the header Sec-Websocket-Protocol, and it must
    comply to the following:
    - The header is formatted as follows; Sec-WebSocket-Protocol: ocpp<Selected OCPP version>

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: step 2 follows OCPP 2.0.1 Part 4, 3.2 Server response, where the test case's wording
differs from it: "If the CSMS does not agree to using one of the subprotocols offered by the client, it MUST complete
the WebSocket handshake with a response without a Sec-WebSocket-Protocol header and then immediately close the
WebSocket connection." The step passes when the handshake completes without a subprotocol and the CSMS then closes the
connection within CLOSE_TIMEOUT seconds; the close code and reason are not checked, as OCPP names none. A CSMS that
refuses the HTTP upgrade instead, as the test case words it, fails. Step 1 retries a refused connection, as a Charging
Station does (CSMS_CONNECT_ATTEMPTS), so that a CSMS that briefly refuses a station that has just disconnected is not
taken for one that refuses the subprotocol; a refusal on every attempt fails.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity. A 2.0.1 station: <Selected OCPP version> is 2.0.1
                              (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    CSMS_CONNECT_ATTEMPTS   - the connection attempts of step 1 when the CSMS refuses the handshake (default 4)
"""

import asyncio
import os

import pytest
from websockets import InvalidStatusCode

from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
# How long the CSMS may take to close a connection that it upgraded without a subprotocol (Part 4, 3.2:
# "immediately").
CLOSE_TIMEOUT = 5


@pytest.mark.asyncio
async def test_tc_b_58():
    """WebSocket Subprotocol validation: the CSMS closes a connection with no supported OCPP version and selects
    a supported one."""
    uri = station_url(BASIC_AUTH_CP)
    headers = get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None

    # 1. The Test System connects with Sec-WebSocket-Protocol: ocpp0.1
    # 2. The CSMS does not use the subprotocol: it completes the handshake without a Sec-WebSocket-Protocol header and
    #    then immediately closes the connection (Part 4, 3.2)
    try:
        ws = await connect_station(uri=uri, subprotocols=['ocpp0.1'], extra_headers=headers, ssl=ssl_ctx)
    except InvalidStatusCode as exc:
        pytest.fail(f"The CSMS refused the HTTP upgrade (status {exc.status_code}). OCPP 2.0.1 Part 4, 3.2: when it "
                    f"does not agree to any subprotocol the Charging Station offers, it MUST complete the WebSocket "
                    f"handshake with a response without a Sec-WebSocket-Protocol header and then immediately close "
                    f"the connection")
    assert ws.subprotocol is None, (
        f"The CSMS agreed to subprotocol {ws.subprotocol!r}, which names no OCPP version. Part 4, 3.2: when it does "
        f"not agree to any subprotocol the Charging Station offers, it MUST answer without a Sec-WebSocket-Protocol "
        f"header")
    try:
        await asyncio.wait_for(ws.wait_closed(), CLOSE_TIMEOUT)
    except asyncio.TimeoutError:
        pytest.fail(f"The CSMS completed the handshake without a subprotocol, but did not close the connection "
                    f"within {CLOSE_TIMEOUT} s (Part 4, 3.2: it closes it immediately)")

    # 3. The Test System reconnects with Sec-WebSocket-Protocol: ocpp0.1,ocpp2.0.1
    # 4. The CSMS accepts the connection attempt and upgrades the connection to a WebSocket connection.
    ws = await connect_station(uri=uri, subprotocols=['ocpp0.1', 'ocpp2.0.1'], extra_headers=headers, ssl=ssl_ctx)
    try:
        assert ws.open
        # Tool validations step 4: the HTTP upgrade response has the header Sec-WebSocket-Protocol: ocpp2.0.1
        assert ws.subprotocol == 'ocpp2.0.1', f"Expected the subprotocol ocpp2.0.1, got {ws.subprotocol}"
        response_subprotocol = ws.response_headers.get('Sec-WebSocket-Protocol')
        assert response_subprotocol == 'ocpp2.0.1', \
            f"Expected the response header Sec-WebSocket-Protocol: ocpp2.0.1, got {response_subprotocol}"
    finally:
        await ws.close()
