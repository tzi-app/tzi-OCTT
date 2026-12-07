"""
Test case name      Basic Authentication - Invalid password
Test case Id        TC_A_03_CSMS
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
1. The Test System sends a HTTP upgrade request without an Authorization header.
2. The CSMS rejects the connection upgrade request.
3. The Test System sends a HTTP upgrade request with an Authorization header, containing a username/password
   combination.
4. The CSMS validates the username/password combination AND rejects the connection upgrade request.
Note(s):
- The Authorization header is formatted as follows:
  AUTHORIZATION: Basic <Base64 encoded(<Configured ChargingStationId>:<randomly chosen identifierString with a
  sufficiently high entropy, consisting of minimum 16 and maximum 40 characters (alpha-numeric characters and the
  special characters allowed by identifierString)>)>

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Following the specification: the rejection of step 2, a request without credentials, must be HTTP status 401, as in
Part 2, figures 2 and 3 ("HTTP/401 Authorization Required"). The rejection of step 4 may be any HTTP error status, or
the CSMS closing the connection.

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS      - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1  - the address of the CSMS for security profile 1, the station's profile
                        (default empty: CSMS_ADDRESS)
    TLS_CA_CERT       - the CA certificate that the station verifies the CSMS's server certificate with, at a wss://
                        address (default certs/ca.pem)
    CP201_SP1         - <Configured ChargingStationId>: the station's identity, and the username of step 3
                        (default CP201_SP1)
"""

import logging
import os
import random
import string

import pytest
from websockets.exceptions import InvalidMessage, InvalidStatusCode

from utils import build_default_ssl_context, connect_station, get_basic_auth_headers, station_url

BASIC_AUTH_CP = os.environ['CP201_SP1']

# The characters of an identifierString (Part 2, 1. Generic): a-z, A-Z, 0-9, '*', '-', '_', '=', ':', '+', '|', '@', '.'
IDENTIFIER_STRING_CHARACTERS = string.ascii_letters + string.digits + '*-_=:+|@.'


def _random_identifier_string(min_len=16, max_len=40):
    """A randomly chosen identifierString of 16 to 40 characters, the password of the test case's note."""
    return ''.join(random.choices(IDENTIFIER_STRING_CHARACTERS, k=random.randint(min_len, max_len)))


async def _upgrade_request(headers):
    """Sends a HTTP upgrade request with these headers, once. Returns the HTTP status of the CSMS's rejection, or
    None when the CSMS closed the connection without an HTTP response; fails the test when the CSMS upgrades the
    connection."""
    uri = station_url(BASIC_AUTH_CP)
    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    try:
        ws = await connect_station(uri=uri, attempts=1, subprotocols=['ocpp2.0.1'], extra_headers=headers,
                                   ssl=ssl_ctx)
    except InvalidStatusCode as refusal:
        logging.info(f"The CSMS rejected the connection upgrade request: HTTP {refusal.status_code}")
        return refusal.status_code
    except (InvalidMessage, ConnectionError) as refusal:
        logging.info(f"The CSMS closed the connection without upgrading it: {refusal!r}")
        return None
    await ws.close()
    pytest.fail(f"The CSMS upgraded the connection of a request with headers {sorted(headers)}")


@pytest.mark.asyncio
async def test_tc_a_03():
    # 1. The Test System sends a HTTP upgrade request without an Authorization header.
    # 2. The CSMS rejects the connection upgrade request: HTTP 401 (Part 2, figures 2 and 3)
    status = await _upgrade_request(headers={})
    assert status == 401, \
        f"Expected the CSMS to reject a request without credentials with HTTP 401, got " \
        f"{'no HTTP response' if status is None else status}"

    # 3. The Test System sends a HTTP upgrade request with an Authorization header: Basic
    #    <Base64 encoded(<Configured ChargingStationId>:<randomly chosen identifierString of 16 to 40 characters>)>
    #    (the password of the test case's note)
    # 4. The CSMS validates the username/password combination AND rejects the connection upgrade request: with an
    #    HTTP error status, or by closing the connection
    await _upgrade_request(headers=get_basic_auth_headers(BASIC_AUTH_CP, _random_identifier_string()))
