"""
Test case name      Clear Customer Information - Update Local Authorization List
Test case Id        TC_N_46_CSMS
Use case Id(s)      N10
Requirement(s)      N10.FR.02, N10.FR.08, D01.FR.01, D01.FR.06, D01.FR.18,
System under test   CSMS

Requirement Details:
    N10.FR.02: The CSMS SHALL update the Local Authorization List using the SendLocalListRequest (see D01 - Send Local Authorization List).
        Precondition: When the Customer referred to by the customer identifier is present in the Local Authorization List of a Charging Station
    N10.FR.08: The CSMS SHALL include a reference to a customer by including either an idToken, customerCertificate or customerIdentifier in the CustomerInformationRequest.
    D01.FR.01: SendLocalListRequest SHALL contain the type of update (updateType) and a version number (versionNumber) that the Charging Station MUST associate with the Local Authorization List after it has been updated.
    D01.FR.06: All IdTokens in the Local Authorization List SHALL be unique.
    D01.FR.18: versionNumber in a SendLocalListRequest SHALL be greater than 0.

Description         The CSMS sends a message to the Charging Station to clear (and retrieve) raw customer information,
                    for example to be compliant with local privacy laws. The Charging Station notifies the CSMS by
                    sending one or more reports.
Purpose             To verify if the CSMS updates the local authorization list when customer information, which was
                    present in the local authorization list, has been removed as described at the OCPP specification.
Prerequisite(s)     n/a

Before (Preparations)
Configuration State:   N/a
Memory State:          A local authorization list with <Configured valid_idtoken_idtoken> is configured.
Reusable State:        N/a

Main (Test scenario)
Manual action: Trigger CSMS to CustomerInformationRequest to both report and clear token
<Configured valid_idtoken_idtoken> and <Configured valid_idtoken_type>
1. The CSMS sends a CustomerInformationRequest
2. The Test System responds with a
   CustomerInformationResponse
   with status Accepted
3. The Test System sends a NotifyCustomerInformationRequest
4. The CSMS responds with a
   NotifyCustomerInformationResponse .
Manual action: If not triggered automatically, trigger CSMS to send SendLocalListRequest
with version = <configured local list version> + 1
and updateType = Differential
and localAuthorizationList = [{idToken = {<Configured_valid_idtoken>, <Configured valid_idtoken_type>} }]
5. The CSMS sends a SendLocalListRequest
6 The Test System responds with a SendLocalListResponse with
  status Accepted

Tool validations
* Step 1:
Message CustomerInformationRequest
- report true AND
- clear true AND
- idToken.idToken <Configured valid_idtoken_idtoken>
- idToken.type <Configured valid_idtoken_type>
* Step 5:
Message SendLocalListRequest
- updateType Differential
- versionNumber <configured local list version> + 1
- localAuthorizationListp[0].idToken contains <configured_valid_idtoken_idtoken> and <configured valid_idtoken_type>
- localAuthorizationList[0].idTokenInfo <omitted>

Post scenario validations:
- All messages have been received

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
    VALID_ID_TOKEN          - <Configured valid_idtoken_idtoken>: the idToken of the customer, in the local
                              authorization list of the Memory State, which steps 1 and 5 check (default AABBCC01)
    VALID_ID_TOKEN_TYPE     - <Configured valid_idtoken_type>, which steps 1 and 5 check (default ISO14443)
    The Memory State is reached with the trigger API (call/SendLocalList): the CSMS installs a local authorization list
    (updateType Full) with the idToken, at a version above any before (utils.new_local_list_version, as the other local
    list tests do), and the station accepts it. The version of that list is the <configured local list version> of
    step 5. The first Manual Action is the trigger API's call/CustomerInformation. The second is done only when the CSMS
    has not sent a SendLocalListRequest by itself (N10.FR.02) within CSMS_NO_ACTION_WAIT seconds of step 4: the trigger
    API's call/SendLocalList, with the values of the Manual Action.
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import CustomerInformationStatusEnumType, SendLocalListStatusEnumType, UpdateEnumType

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station, new_local_list_version
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
CSMS_NO_ACTION_WAIT = float(os.environ['CSMS_NO_ACTION_WAIT'])


def is_the_id_token(id_token):
    """Whether an IdTokenType (as the station receives it) is <Configured valid_idtoken_idtoken> of <Configured
    valid_idtoken_type>."""
    return (id_token or {}).get('id_token') == VALID_ID_TOKEN and (id_token or {}).get('type') == VALID_ID_TOKEN_TYPE


@pytest.mark.asyncio
async def test_tc_n_46():
    """Clear Customer Information - Update Local Authorization List."""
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
    # The station answers Accepted: 2. CustomerInformationResponse; 6. SendLocalListResponse (and that of the Memory
    # State)
    cp._customer_information_response_status = CustomerInformationStatusEnumType.accepted
    cp._send_local_list_response_status = SendLocalListStatusEnumType.accepted
    start_task = asyncio.create_task(cp.start())

    # Memory State: a local authorization list with <Configured valid_idtoken_idtoken> is configured: the CSMS installs
    # one at the station, which accepts it
    await cp.wait_for_request(cp._received_send_local_list, send_call(cp_id, "SendLocalList", {
        "versionNumber": new_local_list_version(),
        "updateType": "Full",
        "localAuthorizationList": [{
            "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
            "idTokenInfo": {"status": "Accepted"},
        }],
    }))
    installed = cp._send_local_list_data
    assert any(is_the_id_token(entry.get('id_token')) for entry in installed['local_authorization_list']), \
        f"Expected the CSMS to install a local authorization list with {VALID_ID_TOKEN}, got {installed}"
    # The <configured local list version>: the version of the station's list
    local_list_version = installed['version_number']
    cp._local_list_version = local_list_version
    cp._received_send_local_list.clear()
    cp._send_local_list_data = None
    logging.info(f"TC_N_46 Memory State: local authorization list version {local_list_version} with the idToken")

    # Manual action: trigger CSMS to CustomerInformationRequest to both report and clear the token.
    # 1. The CSMS sends a CustomerInformationRequest; 2. the station responds Accepted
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
    logging.info("TC_N_46 steps 1-2: CustomerInformationRequest answered Accepted")

    # 3. The station sends NotifyCustomerInformationRequest with the customer data it cleared, for the requestId of
    # step 1; 4. the CSMS responds
    await cp.send_notify_customer_information(
        data="Customer information data for the requested idToken.",
        seq_no=0,
        request_id=data['request_id'],
    )

    # Manual action: if not triggered automatically, trigger CSMS to send SendLocalListRequest.
    # 5. The CSMS sends a SendLocalListRequest; 6. the station responds Accepted
    try:
        await asyncio.wait_for(cp._received_send_local_list.wait(), timeout=CSMS_NO_ACTION_WAIT)
        logging.info("TC_N_46 step 5: the CSMS updated the local authorization list by itself")
    except asyncio.TimeoutError:
        await cp.wait_for_request(cp._received_send_local_list, send_call(cp_id, "SendLocalList", {
            "versionNumber": local_list_version + 1,
            "updateType": "Differential",
            "localAuthorizationList": [{
                "idToken": {"idToken": VALID_ID_TOKEN, "type": VALID_ID_TOKEN_TYPE},
            }],
        }))

    # Tool validations step 5
    update = cp._send_local_list_data
    assert update['update_type'] == UpdateEnumType.differential, \
        f"Expected updateType Differential, got {update['update_type']}"
    assert update['version_number'] == local_list_version + 1, \
        f"Expected versionNumber {local_list_version + 1} (the local list version + 1), got {update['version_number']}"
    entries = update['local_authorization_list']
    assert entries, "Expected a localAuthorizationList with the idToken, got none"
    assert is_the_id_token(entries[0].get('id_token')), \
        f"Expected localAuthorizationList[0].idToken {VALID_ID_TOKEN} {VALID_ID_TOKEN_TYPE}, " \
        f"got {entries[0].get('id_token')}"
    assert entries[0].get('id_token_info') is None, \
        f"Expected localAuthorizationList[0].idTokenInfo to be omitted, got {entries[0].get('id_token_info')}"

    logging.info(f"TC_N_46 completed: SendLocalListRequest Differential, version {update['version_number']}")
    await cp.stop_when_quiet(start_task)
    await ws.close()
