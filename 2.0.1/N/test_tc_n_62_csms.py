"""
Test case name      Clear Customer Information - Clear and report - customerIdentifier
Test case Id        TC_N_62_CSMS
Use case Id(s)      N10
Requirement(s)      N10.FR.08
System under test   CSMS

Requirement Details:
    N10.FR.08: The CSMS SHALL include a reference to a customer by including either an idToken, customerCertificate or customerIdentifier in the CustomerInformationRequest.

Description         The CSMS sends a message to the Charging Station to clear (and retrieve) raw customer information,
                    for example to be compliant with local privacy laws. The Charging Station notifies the CSMS by
                    sending one or more reports.
Purpose             To verify if the CSMS sends the request correctly and responds to the notifications as described in
                    the OCPP specification.
Prerequisite(s)     The CSMS supports retrieving / deleting CustomerInformation - CustomerIdentifier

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
   NotifyCustomerInformationResponse

Tool validations
* Step 1:
Message CustomerInformationRequest
- report true
- clear true
- customerIdentifier "OpenChargeAlliance"
- idToken is omitted
- customerCertificate is omitted

Post scenario validations:
- N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    Step 1 asks the CSMS (trigger API call/CustomerInformation) to clear and report the data of the customer
    "OpenChargeAlliance". The station has data about the customer: it removes it and sends it in one
    NotifyCustomerInformationRequest (N10.FR.03).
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

# The customerIdentifier of the test case
CUSTOMER_IDENTIFIER = "OpenChargeAlliance"


@pytest.mark.asyncio
async def test_tc_n_62():
    """Clear Customer Information - Clear and report - customerIdentifier."""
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
        "customerIdentifier": CUSTOMER_IDENTIFIER,
    }))

    # Tool validations step 1: report true, clear true, the customerIdentifier, idToken and customerCertificate omitted
    data = cp._customer_information_data
    assert data['report'] is True, f"Expected report true, got {data['report']}"
    assert data['clear'] is True, f"Expected clear true, got {data['clear']}"
    assert data['customer_identifier'] == CUSTOMER_IDENTIFIER, \
        f"Expected customerIdentifier {CUSTOMER_IDENTIFIER}, got {data['customer_identifier']}"
    assert data['id_token'] is None, f"Expected idToken to be omitted, got {data['id_token']}"
    assert data['customer_certificate'] is None, \
        f"Expected customerCertificate to be omitted, got {data['customer_certificate']}"
    logging.info("TC_N_62 steps 1-2: CustomerInformationRequest answered Accepted")

    # 3. The station sends NotifyCustomerInformationRequest with the customer data it cleared, for the requestId of
    # step 1; 4. the CSMS responds
    await cp.send_notify_customer_information(
        data=f"Customer information data for {CUSTOMER_IDENTIFIER}.",
        seq_no=0,
        request_id=data['request_id'],
    )

    logging.info("TC_N_62 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
