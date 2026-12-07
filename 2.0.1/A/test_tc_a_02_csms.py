"""
Test case name      Basic Authentication - Username does not equal ChargingStationId
Test case Id        TC_A_02_CSMS
Use case Id(s)      A00
Requirement(s)      A00.FR.204
System under test   CSMS

Requirement Details:
    A00.FR.204: The username SHALL be equal to the Charging Station identity, which is the identifying string of the Charging Station as it uses it in the OCPP-J connection URL. When using Basic Authentication, the Charging Station identity may not contain the character ":". Otherwise the CSMS may be unable to separate the username from the password.
        Precondition: A00.FR.203

Description         The Charging Station uses Basic authentication to authenticate itself to the CSMS, when using
                    security profile 1 or 2.
Purpose             To verify whether the CSMS is able to validate the (invalid) Basic authentication credentials
                    provided by the Charging Station at the connection request.
Prerequisite(s)     The CSMS supports security profile 1 and/or 2

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. The Test System sends a HTTP upgrade request with an Authorization header, containing a username/password
   combination.
2. The CSMS validates the username/password combination AND rejects the connection upgrade request.
Note(s):
- The Authorization header is formatted as follows:
  AUTHORIZATION: Basic <Base64 encoded(<Configured ChargingStationId> + Invalid:<Configured basicAuthPassword>)>

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - <Configured ChargingStationId>: the station's identity. The username of step 1 is this
                              identity followed by Invalid (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - <Configured basicAuthPassword>: the password of step 1 (default test1234test1234)
"""

import logging
import os

import pytest
from websockets.exceptions import InvalidMessage, InvalidStatusCode

from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']
TEST_USER_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']


@pytest.mark.asyncio
async def test_tc_a_02():
    # 1. The Test System sends a HTTP upgrade request with an Authorization header: Basic
    #    <Base64 encoded(<Configured ChargingStationId> + Invalid:<Configured basicAuthPassword>)>
    headers = get_basic_auth_headers(BASIC_AUTH_CP + 'Invalid', TEST_USER_PASSWORD)
    uri = station_url(BASIC_AUTH_CP)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None

    # 2. The CSMS validates the username/password combination AND rejects the connection upgrade request: with an
    #    HTTP error status, or by closing the connection. The station connects once.
    try:
        ws = await connect_station(uri=uri, attempts=1, subprotocols=['ocpp2.0.1'], extra_headers=headers,
                                   ssl=ssl_ctx)
    except InvalidStatusCode as refusal:
        logging.info(f"The CSMS rejected the connection upgrade request: HTTP {refusal.status_code}")
    except (InvalidMessage, ConnectionError) as refusal:
        logging.info(f"The CSMS closed the connection without upgrading it: {refusal!r}")
    else:
        await ws.close()
        pytest.fail("The CSMS upgraded the connection, although the username is not the Charging Station identity")
