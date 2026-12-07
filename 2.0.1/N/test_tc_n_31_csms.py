"""
Test case name      Clear Customer Information - Clear and report + no data
Test case Id        TC_N_31_CSMS
Use case Id(s)      N10
Requirement(s)      N10.FR.08
System under test   CSMS

Requirement Details:
    N10.FR.08: The CSMS SHALL include a reference to a customer by including either an idToken, customerCertificate or customerIdentifier in the CustomerInformationRequest.

Description         The CSMS sends a message to the Charging Station to clear (and retrieve) IdToken customer
                    information, for example to be compliant with local privacy laws. The Charging Station notifies the
                    CSMS by sending one or more reports.
Purpose             To verify if the CSMS sends the request correctly and responds on the notifies as described at the
                    OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        N/a

Main (Test scenario)
1. The CSMS sends a CustomerInformationRequest
2. The Test System responds with a
   CustomerInformationResponse
   with status Accepted
3. The Test System sends a NotifyCustomerInformationRequest
4. The CSMS responds with a
   NotifyCustomerInformationResponse .

Tool validations
* Step 1:
Message CustomerInformationRequest
- report true
- clear true
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Following the specification: the CustomerInformationRequest of step 1 refers to the customer with the idToken only:
customerCertificate and customerIdentifier are omitted (N10.FR.08: either an idToken, customerCertificate or
customerIdentifier; N09.FR.09: "Only one value for either idToken, customerCertificate or customerIdentifier may be
provided").

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN          - <Configured valid_idtoken_idtoken>: the idToken of the customer, which step 1 checks
                              (default AABBCC01)
    VALID_ID_TOKEN_TYPE     - <Configured valid_idtoken_type>, which step 1 checks (default ISO14443)
    Step 1 asks the CSMS (trigger API call/CustomerInformation) to clear and report the data of the customer of the
    idToken. The station has no data about the customer: it sends one NotifyCustomerInformationRequest indicating that
    no data was found (N10.FR.04), with data set to an empty string as for a report without data (N09.FR.06).
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import CustomerInformationStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']


@pytest.mark.asyncio
async def test_tc_n_31():
    """Clear Customer Information - Clear and report + no data."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if uri.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    # 2. The station responds with CustomerInformationResponse status Accepted
    cp._customer_information_response_status = CustomerInformationStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # 1. The CSMS sends a CustomerInformationRequest
    await cp.wait_for_request(cp._received_customer_information, send_call(cp_id, "CustomerInformation", {
        "requestId": 1,
        "report": True,
        "clear": True,
        "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
    }))

    # Tool validations step 1: report true, clear true, the idToken
    data = cp._customer_information_data
    assert data['report'] is True, f"Expected report true, got {data['report']}"
    assert data['clear'] is True, f"Expected clear true, got {data['clear']}"
    id_token = data['id_token'] or {}
    assert id_token.get('id_token') == VALID_ID_TOKEN, \
        f"Expected idToken.idToken {VALID_ID_TOKEN}, got {id_token.get('id_token')}"
    assert id_token.get('type') == VALID_ID_TOKEN_TYPE, \
        f"Expected idToken.type {VALID_ID_TOKEN_TYPE}, got {id_token.get('type')}"
    # The idToken is the only reference to the customer (N10.FR.08)
    assert data['customer_certificate'] is None and data['customer_identifier'] is None, \
        f"Expected the idToken as the only reference to the customer, got customerCertificate " \
        f"{data['customer_certificate']} and customerIdentifier {data['customer_identifier']} too (N10.FR.08)"
    logging.info("TC_N_31 steps 1-2: CustomerInformationRequest answered Accepted")

    # 3. The station has no information about the customer: one NotifyCustomerInformationRequest indicating that no
    # data was found (N10.FR.04): data set to an empty string, for the requestId of step 1; 4. the CSMS responds
    await cp.send_notify_customer_information(
        data="",
        seq_no=0,
        request_id=data['request_id'],
    )

    logging.info("TC_N_31 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
