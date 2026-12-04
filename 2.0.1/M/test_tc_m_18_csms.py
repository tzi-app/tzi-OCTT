"""
TC_M_18 - Retrieve certificates from Charging Station - All certificateTypes
Use case: M03 | Requirements: M03.FR.01
M03.FR.01: After receiving a GetInstalledCertificateIdsRequest The Charging Station SHALL respond with a GetInstalledCertificateIdsResponse.
    Precondition: After receiving a GetInstalledCertificateIdsRequest
System under test: CSMS

Description:
    The CSMS is able to retrieve the certificates installed at the Charging Station using the
    GetInstalledCertificateIdsRequest message.

Purpose:
    To verify if the CSMS is able to retrieve the hashData from all Root CA and V2GCertificateChain
    certificates stored at the Charging Station.

Main:
    Manual Action: Trigger the CSMS to send a GetInstalledCertificateIdsRequest without certificateType.
    1. The CSMS sends a GetInstalledCertificateIdsRequest
    2. The OCTT responds with a GetInstalledCertificateIdsResponse
       with status = Accepted
       certificateHashDataChain contains the hashData of all certificates stored at the OCTT truststore.

Tool validations:
    * Step 1: GetInstalledCertificateIdsRequest
      - certificateType is omitted

Configuration:
    CSMS_ADDRESS              - WebSocket URL of the CSMS
    BASIC_AUTH_CP             - Charge Point identifier
    BASIC_AUTH_CP_PASSWORD    - Charge Point password
    CONFIGURED_CONNECTOR_ID   - Connector id (default 1)
    CSMS_ACTION_TIMEOUT       - Seconds to wait for CSMS action (default 30)
"""
import asyncio
import logging
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ocpp.v201.enums import (
    RegistrationStatusEnumType,
    ConnectorStatusEnumType,
    GetCertificateIdUseEnumType,
    GetInstalledCertificateStatusEnumType,
    HashAlgorithmEnumType,
)

from tzi_charge_point import TziChargePoint
from utils import get_basic_auth_headers, build_default_ssl_context, connect_station, finish_manual_action
from utils import station_url
from trigger import send_call

logging.basicConfig(level=logging.INFO)

CSMS_ADDRESS = os.environ['CSMS_ADDRESS']
BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONNECTOR_ID = int(os.environ['CONFIGURED_CONNECTOR_ID'])
CSMS_ACTION_TIMEOUT = int(os.environ['CSMS_ACTION_TIMEOUT'])


@pytest.mark.asyncio
async def test_tc_m_18():
    """Retrieve certificates from Charging Station - All certificateTypes."""
    cp_id = BASIC_AUTH_CP
    uri = station_url(cp_id)
    headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)

    ssl_ctx = build_default_ssl_context() if CSMS_ADDRESS.startswith('wss://') else None
    ws = await connect_station(
        uri=uri,
        subprotocols=['ocpp2.0.1'],
        extra_headers=headers,
        ssl=ssl_ctx,
    )
    time.sleep(0.5)

    cp = TziChargePoint(cp_id, ws)
    # Return all certificate types in response
    cp._get_installed_certificate_ids_response_status = GetInstalledCertificateStatusEnumType.accepted
    cp._get_installed_certificate_ids_response_chain = [
        {
            'certificate_type': GetCertificateIdUseEnumType.csms_root_certificate,
            'certificate_hash_data': {
                'hash_algorithm': HashAlgorithmEnumType.sha256,
                'issuer_name_hash': 'aabbccdd' * 8,
                'issuer_key_hash': 'eeff0011' * 8,
                'serial_number': '01020304',
            },
        },
        {
            'certificate_type': GetCertificateIdUseEnumType.manufacturer_root_certificate,
            'certificate_hash_data': {
                'hash_algorithm': HashAlgorithmEnumType.sha256,
                'issuer_name_hash': '11223344' * 8,
                'issuer_key_hash': '55667788' * 8,
                'serial_number': '05060708',
            },
        },
        {
            'certificate_type': GetCertificateIdUseEnumType.v2g_root_certificate,
            'certificate_hash_data': {
                'hash_algorithm': HashAlgorithmEnumType.sha256,
                'issuer_name_hash': '99aabbcc' * 8,
                'issuer_key_hash': 'ddeeff00' * 8,
                'serial_number': '09101112',
            },
        },
        {
            'certificate_type': GetCertificateIdUseEnumType.v2g_certificate_chain,
            'certificate_hash_data': {
                'hash_algorithm': HashAlgorithmEnumType.sha256,
                'issuer_name_hash': 'aabb1122' * 8,
                'issuer_key_hash': 'ccdd3344' * 8,
                'serial_number': '13141516',
            },
        },
    ]
    start_task = asyncio.create_task(cp.start())

    # Boot and establish session
    boot_response = await cp.send_boot_notification()
    assert boot_response.status == RegistrationStatusEnumType.accepted

    await cp.send_status_notification(CONNECTOR_ID, ConnectorStatusEnumType.available)

    # Step 1: Trigger CSMS to send GetInstalledCertificateIdsRequest (no certificateType)
    async def trigger_get_certs():
        await asyncio.sleep(1)
        await send_call(cp_id, "GetInstalledCertificateIds", {})
    trigger_task = asyncio.create_task(trigger_get_certs())
    await asyncio.wait_for(
        cp._received_get_installed_certificate_ids.wait(),
        timeout=CSMS_ACTION_TIMEOUT,
    )
    await finish_manual_action(trigger_task)

    # Validate request content
    assert cp._get_installed_certificate_ids_data is not None

    # Tool validation: certificateType is omitted
    cert_type = cp._get_installed_certificate_ids_data['certificate_type']
    assert cert_type is None, \
        f"Expected certificateType to be omitted (None), got {cert_type}"

    logging.info("TC_M_18 completed successfully")
    await cp.stop_when_quiet(start_task)
    await ws.close()
