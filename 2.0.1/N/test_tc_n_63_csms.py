"""
Test case name      Clear Customer Information - Clear and report - customerCertificate
Test case Id        TC_N_63_CSMS
Use case Id(s)      N10
Requirement(s)      N10.FR.08
System under test   CSMS

Requirement Details:
    N10.FR.08: The CSMS SHALL include a reference to a customer by including either an idToken, customerCertificate or customerIdentifier in the CustomerInformationRequest.

Description         The CSMS sends a message to the Charging Station to clear (and retrieve) a customer certificate,
                    for example to be compliant with local privacy laws. The Charging Station notifies the CSMS by
                    sending one or more reports.
Purpose             To verify if the CSMS sends the request correctly and responds to the notifications as described in
                    the OCPP specification.
Prerequisite(s)     The CSMS supports retrieving / deleting CustomerInformation - CustomerCertificate

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State:        N/a

Main (Test scenario)
1. The CSMS sends a CustomerInformationRequest with
   specific hash data <customer certificate hash data>.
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
- customerCertificate contains <customer certificate hash data>

Post scenario validations:
- N/a

--- Not part of the official test case ---

Following the specification: the CustomerInformationRequest of step 1 refers to the customer with the
customerCertificate only: idToken and customerIdentifier are omitted (N10.FR.08: either an idToken, customerCertificate
or customerIdentifier; N09.FR.09: "Only one value for either idToken, customerCertificate or customerIdentifier may be
provided").

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS            - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1        - the address of the CSMS for security profile 1, the station's profile
                              (default empty: CSMS_ADDRESS)
    TLS_CA_CERT             - the CA certificate that the station verifies the CSMS's server certificate with, at a
                              wss:// address (default certs/ca.pem)
    CP201_SP1               - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD  - the station's Basic Auth password (default test1234test1234)
    <customer certificate hash data> is the CertificateHashDataType (SHA256) of the customer's contract certificate,
    certs/contract_leaf.pem (CN = the configured eMAID), issued by certs/contract_sub_ca.pem. Step 1 asks the CSMS
    (trigger API call/CustomerInformation) to clear and report the data of that customer; the test compares the
    customerCertificate of the request with the hash data (the hexadecimal values regardless of letter case). The
    station has data about the customer: it removes it and sends it in one NotifyCustomerInformationRequest (N10.FR.03).
"""
import asyncio
import logging
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import CustomerInformationStatusEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station, certificate_hash_data
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']

_CERTS = Path(__file__).resolve().parents[2] / 'certs'
# <customer certificate hash data>: the hash data of the customer's contract certificate (snake_case keys)
CUSTOMER_CERTIFICATE_HASH_DATA = certificate_hash_data(
    (_CERTS / 'contract_leaf.pem').read_text(), (_CERTS / 'contract_sub_ca.pem').read_text(), 'SHA256')


def same_hash_data(received, expected):
    """Whether a CertificateHashDataType of a request is the expected one: the same hashAlgorithm, and the same
    hexadecimal issuerNameHash, issuerKeyHash and serialNumber, regardless of letter case."""
    if not isinstance(received, dict) or received.get('hash_algorithm') != expected['hash_algorithm']:
        return False
    return all(str(received.get(field, '')).lower() == expected[field].lower()
               for field in ('issuer_name_hash', 'issuer_key_hash', 'serial_number'))


@pytest.mark.asyncio
async def test_tc_n_63():
    """Clear Customer Information - Clear and report - customerCertificate."""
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

    # 1. The CSMS sends a CustomerInformationRequest with <customer certificate hash data>
    await cp.wait_for_request(cp._received_customer_information, send_call(cp_id, "CustomerInformation", {
        "requestId": 1,
        "report": True,
        "clear": True,
        "customerCertificate": {
            "hashAlgorithm": CUSTOMER_CERTIFICATE_HASH_DATA['hash_algorithm'],
            "issuerNameHash": CUSTOMER_CERTIFICATE_HASH_DATA['issuer_name_hash'],
            "issuerKeyHash": CUSTOMER_CERTIFICATE_HASH_DATA['issuer_key_hash'],
            "serialNumber": CUSTOMER_CERTIFICATE_HASH_DATA['serial_number'],
        },
    }))

    # Tool validations step 1: report true, clear true, customerCertificate contains <customer certificate hash data>
    data = cp._customer_information_data
    assert data['report'] is True, f"Expected report true, got {data['report']}"
    assert data['clear'] is True, f"Expected clear true, got {data['clear']}"
    assert same_hash_data(data['customer_certificate'], CUSTOMER_CERTIFICATE_HASH_DATA), \
        f"Expected customerCertificate {CUSTOMER_CERTIFICATE_HASH_DATA}, got {data['customer_certificate']}"
    # The customerCertificate is the only reference to the customer (N10.FR.08)
    assert data['id_token'] is None and data['customer_identifier'] is None, \
        f"Expected the customerCertificate as the only reference to the customer, got idToken {data['id_token']} " \
        f"and customerIdentifier {data['customer_identifier']} too (N10.FR.08)"
    logging.info("TC_N_63 steps 1-2: CustomerInformationRequest answered Accepted")

    # 3. The station sends NotifyCustomerInformationRequest with the customer data it cleared, for the requestId of
    # step 1; 4. the CSMS responds
    await cp.send_notify_customer_information(
        data="Customer information data for the requested customerCertificate.",
        seq_no=0,
        request_id=data['request_id'],
    )

    logging.info("TC_N_63 completed")
    await cp.stop_when_quiet(start_task)
    await ws.close()
