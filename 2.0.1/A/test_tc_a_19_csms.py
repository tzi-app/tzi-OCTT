"""
Test case name      Upgrade Charging Station Security Profile - Accepted
Test case Id        TC_A_19_CSMS
Use case Id(s)      A05
Requirement(s)      A05.FR.04, A05.FR.07
System under test   CSMS

Requirement Details:
    A05.FR.04: The Charging Station SHALL respond with SetVariablesResponse(Accepted)
        Precondition: The Charging Station receives SetVariablesRequest for NetworkConfigurationPriority containing profile slots for NetworkConnectionProfiles with a 'securityProfile' value equal to or higher than the current value AND all prerequisites are met
    A05.FR.07: The CSMS SHALL NOT allow the Charging Station to connect with a lower security profile anymore.
        Precondition: A05.FR.06

Description         The CSMS updates the connection details on the Charging Station, to increase the security profile
                    level.
Purpose             To verify if the CSMS is able to set a new network connection profile at one of the by the Charging
                    Station defined configuration slots with a higher security profile than currently configured.
Prerequisite(s)     - Security profile must be set to 1 or 2.
                    - If Security profile is set to 1, then a trusted certificate must be installed.

Before (Preparations)
Configuration State:   N/a
Memory State:          If configured <Security profile> is 2, then RenewChargingStationCertificate
                       The Test System uses this certificate during the TLS handshake when connecting with security
                       profile 3.
Reusable State(s):     N/a

Main (Test scenario)
Manual Action: Request the CSMS to set a new NetworkConnectionProfile with a security profile level one higher than
currently configured
1. The CSMS sends a SetNetworkProfileRequest
2. The Test System responds with a SetNetworkProfileResponse
   With status Accepted
Manual Action: Request the CSMS to change the NetworkConfigurationPriority to one that contains the configurationSlot
of the new NetworkConnectionProfile from step 1
3. The CSMS sends a SetVariablesRequest
4. The Test System responds with a SetVariablesResponse with status Accepted
Manual Action: Request the CSMS to reboot the Charging Station
5. The CSMS sends a ResetRequest
6. The Test System responds with a ResetResponse
   with status Accepted
7. The Test System reconnects to the CSMS using the new NetworkProfile, containing the upgraded security profile
   <Configured securityProfile + 1>.
8. The CSMS accepts the connection attempt.
9. Execute Reusable State Booted
10. The Test System reconnects to the CSMS using the original NetworkProfile, containing the lower security profile.
11. The CSMS shall not accept the connection attempt.
Note(s):
- This is done to ensure that the CSMS does not accept a connection using the lower security profile anymore.
12. The Test System reconnects to the CSMS using the new NetworkProfile, containing the upgraded security profile
    <Configured securityProfile + 1>.
13. The CSMS accepts the connection attempt.
Note(s):
- This is done to restore the connection before ending the testcase.

Tool validations
* Step 1:
    Message SetNetworkProfileRequest
    - connectionData.messageTimeout <Configured messageTimeout>
    - connectionData.ocppInterface <Configured ocppInterface>
    - connectionData.ocppTransport JSON
    - connectionData.ocppVersion OCPP20
    - connectionData.securityProfile <Configured securityProfile + 1>
* Step 3:
    Message SetVariablesRequest
    setVariableData:
    - variable.name = "NetworkConfigurationPriority"
    - component.name = "OCPPCommCtrlr"
    - attributeValue = <contains configurationSlot provided at step 1>
* Step 11:
    When upgrading a Charging Station to a higher security profile, a CSMS has several options regarding which
    endpoint to use. This affects the way the CSMS is able to detect it needs to reject the incoming connection
    attempt.
    In case of having upgraded from security profile 2 to 3, but there is an incoming connection attempt using
    security profile 2:
    When the same endpoint is used, then it depends on the CSMS endpoint configuration.
    - When the CSMS does a full switch and only allows TLS handshakes when a client certificate is provided, then the
      TLS handshake is rejected.
    - When the CSMS only requires this Charging Station to use a client certificate, then it accepts the TLS handshake
      (because it will be unable to detect which Charging Station is connecting) and it rejects the HTTP request to
      establish the WebSocket connection.
    When a different port or a whole different endpoint is used for the upgrade, then on the original endpoint the
    CSMS accepts the TLS handshake and it rejects the HTTP request to establish the WebSocket connection (because this
    Charging Station is not allowed to connect with security profile 2 anymore).
    In case of security profile 1, the case is always the same. The CSMS shall always reject the HTTP request to
    establish the WebSocket connection, because TLS is required for this Charging Station.

Post scenario validations:
The Test System and the CSMS are connected.

--- Not part of the official test case ---

Following the specification: the BootNotificationRequest of the Booted state (step 9) has reason RemoteReset, not
PowerUp: the station boots because of the ResetRequest of step 5 (B01.FR.09). On security profile 3 it also carries
chargingStation.serialNumber, the CN of the client certificate, which the CSMS checks (B01.FR.11, B01.FR.12).

Configuration (tzi-OCTT settings)
    CONFIGURED_SECURITY_PROFILE         - <Configured securityProfile>: the security profile that the station upgrades
                                          from, 1 or 2. The test is skipped otherwise (default 2)
    CSMS_ADDRESS                        - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                    - the address of the CSMS for security profile 1, where the station connects
                                          with it when <Configured securityProfile> is 1. Security profile 1 has no TLS:
                                          at a wss:// address its connection of step 10 looks like one of profile 2
                                          (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP2                    - the address of the CSMS for security profile 2, where the station connects
                                          with it. When <Configured securityProfile> is 1, it is also the ocppCsmsUrl
                                          that the Manual Action of step 1 asks for (default empty: CSMS_ADDRESS)
    CSMS_ADDRESS_SP3                    - the address of the CSMS for security profile 3, where the station connects
                                          with it after the upgrade from 2, and then the ocppCsmsUrl that the Manual
                                          Action of step 1 asks for (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                         - the CA certificate that the station verifies the CSMS's server certificate
                                          with. It is also the configured CSMS Root certificate: the trusted certificate
                                          of the prerequisite for security profile 1, and the issuer of the certificate
                                          of RenewChargingStationCertificate (default certs/ca.pem)
    CP201_SP1                           - the station when <Configured securityProfile> is 1 (default CP201_SP1)
    CP201_SP2                           - the station when <Configured securityProfile> is 2 (default CP202_SP2)
    BASIC_AUTH_CP_PASSWORD              - the station's Basic Auth password on security profiles 1 and 2
                                          (default test1234test1234)
    TLS_CLIENT_CERT                     - the client certificate whose CN is the station's serial number: the CN of the
                                          CSR of RenewChargingStationCertificate, and the chargingStation.serialNumber
                                          of the boot of step 9 on security profile 3. The connections with security
                                          profile 3 use the renewed certificate (default certs/client.pem)
    CONFIGURED_CSR_COUNTRY              - the country (C) of the subject of the CSR of RenewChargingStationCertificate
                                          (default NL)
    CONFIGURED_CSR_ORGANIZATION         - the organization (O) of the subject of that CSR (default TZI Test)
    CONFIGURED_CSR_ORGANIZATIONAL_UNIT  - the organizational unit (OU) of the subject of that CSR (default OCTT)
    CONFIGURED_CONFIGURATION_SLOT       - the configurationSlot that the Manual Action of step 1 asks for (default 1)
    CONFIGURED_MESSAGE_TIMEOUT          - <Configured messageTimeout>, of step 1 (default 30)
    CONFIGURED_OCPP_INTERFACE           - <Configured ocppInterface>, of step 1 (default Wired0)
    CONFIGURED_NUMBER_OF_EVSES          - the EVSEs whose connector the Booted state of step 9 reports: 1 to this number
                                          (default 1)
    CONFIGURED_CONNECTOR_ID             - the connector of each EVSE (default 1)
    The test leaves the station at <Configured securityProfile + 1> in the CSMS: restore its security profile before a
    rerun (CSMS_SETUP.md, step 10).
"""

import asyncio
import os
import time
import logging

import pytest
from websockets.exceptions import InvalidHandshake

from ocpp.v201.enums import (
    SetVariableStatusEnumType, ResetStatusEnumType,
    SetNetworkProfileStatusEnumType,
)

from reusable_states.booted import booted
from reusable_states.renew_charging_station_certificate import renew_charging_station_certificate
from tzi_charge_point import TziChargePoint
from trigger import send_call
from utils import (
    get_basic_auth_headers, create_ssl_context,
    save_private_key_to_temp, save_cert_chain_to_temp, connect_station)
from utils import station_url
from utils import csms_address

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
TLS_CA_CERT = os.environ['TLS_CA_CERT']
TLS_CLIENT_CERT = os.environ['TLS_CLIENT_CERT']
TLS_CLIENT_KEY = os.environ['TLS_CLIENT_KEY']
# <Configured securityProfile>, and the station that connects with it
CONFIGURED_SECURITY_PROFILE = int(os.environ['CONFIGURED_SECURITY_PROFILE'])
STATIONS = {1: os.environ['CP201_SP1'], 2: os.environ['CP201_SP2']}
# The network connection profile of the Manual Action: <Configured messageTimeout>, <Configured ocppInterface>
CONFIGURED_CONFIGURATION_SLOT = int(os.environ['CONFIGURED_CONFIGURATION_SLOT'])
CONFIGURED_MESSAGE_TIMEOUT = int(os.environ['CONFIGURED_MESSAGE_TIMEOUT'])
CONFIGURED_OCPP_INTERFACE = os.environ['CONFIGURED_OCPP_INTERFACE']


async def connect_with_profile(cp_id, security_profile, client_cert=None, client_key=None, attempts=None):
    """Connect to CSMS using the specified security profile. attempts=1 when the CSMS is to refuse the
    connection."""
    if security_profile == 1:
        # SP1: Basic Auth; TLS (server cert only) only at a wss:// address, as OCPP's profile 1 has none
        uri = station_url(cp_id, security_profile)
        ssl_ctx = create_ssl_context(ca_cert=TLS_CA_CERT) if uri.startswith('wss://') else None
        headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)
        return await connect_station(
            uri=uri,
            attempts=attempts,
            subprotocols=['ocpp2.0.1'],
            extra_headers=headers,
            ssl=ssl_ctx,
        )
    elif security_profile == 2:
        # SP2: Basic Auth over WSS (TLS)
        uri = station_url(cp_id, security_profile)
        ssl_ctx = create_ssl_context(ca_cert=TLS_CA_CERT)
        headers = get_basic_auth_headers(cp_id, BASIC_AUTH_CP_PASSWORD)
        return await connect_station(
            uri=uri,
            attempts=attempts,
            subprotocols=['ocpp2.0.1'],
            extra_headers=headers,
            ssl=ssl_ctx,
        )
    elif security_profile == 3:
        # SP3: Client Cert over WSS (mTLS, no basic auth)
        uri = station_url(cp_id, security_profile)
        ssl_ctx = create_ssl_context(
            ca_cert=TLS_CA_CERT,
            client_cert=client_cert or TLS_CLIENT_CERT,
            client_key=client_key or TLS_CLIENT_KEY,
        )
        return await connect_station(
            uri=uri,
            attempts=attempts,
            subprotocols=['ocpp2.0.1'],
            ssl=ssl_ctx,
        )
    else:
        raise ValueError(f"Unsupported security profile: {security_profile}")


@pytest.mark.asyncio
async def test_tc_a_19():
    if CONFIGURED_SECURITY_PROFILE not in STATIONS:
        pytest.skip(f"Prerequisite: the security profile must be set to 1 or 2, not {CONFIGURED_SECURITY_PROFILE} "
                    f"(CONFIGURED_SECURITY_PROFILE)")
    initial_security_profile = CONFIGURED_SECURITY_PROFILE
    new_security_profile = initial_security_profile + 1
    cp_id = STATIONS[initial_security_profile]
    new_client_cert = None
    new_client_key = None

    ws = await connect_with_profile(cp_id, initial_security_profile)
    time.sleep(0.5)
    cp = TziChargePoint(cp_id, ws)
    start_task = asyncio.create_task(cp.start())

    try:
        # Memory State: If configured <Security profile> is 2, then RenewChargingStationCertificate. The Test System
        # uses this certificate during the TLS handshake when connecting with security profile 3.
        if initial_security_profile == 2:
            certificate_chain, private_key = await renew_charging_station_certificate(cp)
            new_client_cert = save_cert_chain_to_temp(certificate_chain)
            new_client_key = save_private_key_to_temp(private_key)
            logging.info("Memory State: RenewChargingStationCertificate completed")

        # Manual Action: Request the CSMS to set a new NetworkConnectionProfile with a security profile level one
        #                higher than currently configured
        # 1. The CSMS sends a SetNetworkProfileRequest
        # 2. The Test System responds with a SetNetworkProfileResponse With status Accepted
        cp._set_network_profile_response_status = SetNetworkProfileStatusEnumType.accepted
        await cp.wait_for_request(cp._received_set_network_profile, send_call(cp_id, 'SetNetworkProfile', {
            'configurationSlot': CONFIGURED_CONFIGURATION_SLOT,
            'connectionData': {
                'messageTimeout': CONFIGURED_MESSAGE_TIMEOUT,
                'ocppCsmsUrl': csms_address(new_security_profile),
                'ocppInterface': CONFIGURED_OCPP_INTERFACE,
                'ocppTransport': 'JSON',
                'ocppVersion': 'OCPP20',
                'securityProfile': new_security_profile,
            },
        }))
        configuration_slot = cp._set_network_profile_data['configuration_slot']
        conn_data = cp._set_network_profile_data['connection_data']

        # Tool validations step 1: messageTimeout <Configured messageTimeout>, ocppInterface <Configured
        # ocppInterface>, ocppTransport JSON, ocppVersion OCPP20, securityProfile <Configured securityProfile + 1>
        expected = {
            ('message_timeout', 'messageTimeout'): CONFIGURED_MESSAGE_TIMEOUT,
            ('ocpp_interface', 'ocppInterface'): CONFIGURED_OCPP_INTERFACE,
            ('ocpp_transport', 'ocppTransport'): 'JSON',
            ('ocpp_version', 'ocppVersion'): 'OCPP20',
            ('security_profile', 'securityProfile'): new_security_profile,
        }
        for (field, name), value in expected.items():
            assert conn_data.get(field) == value, f"Expected connectionData.{name} {value}, got: {conn_data.get(field)}"

        logging.info(f"Received SetNetworkProfileRequest: slot={configuration_slot}, connectionData={conn_data}")

        # Manual Action: Request the CSMS to change the NetworkConfigurationPriority to one that contains the
        #                configurationSlot of the new NetworkConnectionProfile from step 1
        # 3. The CSMS sends a SetVariablesRequest
        # 4. The Test System responds with a SetVariablesResponse with status Accepted
        cp._set_variables_response_status = SetVariableStatusEnumType.accepted
        await cp.wait_for_request(cp._received_set_variables, send_call(cp_id, 'SetVariables', {
            'setVariableData': [{
                'attributeValue': str(configuration_slot),
                'component': {'name': 'OCPPCommCtrlr'},
                'variable': {'name': 'NetworkConfigurationPriority'},
            }],
        }))

        # Tool validations step 3: variable.name "NetworkConfigurationPriority", component.name "OCPPCommCtrlr",
        # attributeValue contains the configurationSlot of step 1 (a comma separated list of slots)
        set_var = next((data for data in cp._set_variables_data
                        if data.get('variable', {}).get('name') == 'NetworkConfigurationPriority'), None)
        assert set_var is not None, \
            f"Expected a setVariableData entry for NetworkConfigurationPriority, got: {cp._set_variables_data}"
        assert set_var.get('component', {}).get('name') == 'OCPPCommCtrlr', \
            f"Expected OCPPCommCtrlr component, got: {set_var}"
        attr_value = str(set_var.get('attribute_value', ''))
        assert str(configuration_slot) in [slot.strip() for slot in attr_value.split(',')], \
            f"Expected attributeValue to contain configurationSlot {configuration_slot}, got: {attr_value}"

        logging.info(f"Received SetVariablesRequest: NetworkConfigurationPriority = {attr_value}")

        # Manual Action: Request the CSMS to reboot the Charging Station
        # 5. The CSMS sends a ResetRequest
        # 6. The Test System responds with a ResetResponse with status Accepted
        cp._reset_response_status = ResetStatusEnumType.accepted
        await cp.wait_for_request(cp._received_reset, send_call(cp_id, 'Reset', {'type': 'Immediate'}))
        logging.info(f"Received ResetRequest: {cp._reset_data}")

        # The station reboots
        await cp.stop_when_quiet(start_task)
        await ws.close()

        # 7. The Test System reconnects to the CSMS using the new NetworkProfile, containing the upgraded security
        #    profile <Configured securityProfile + 1>.
        # 8. The CSMS accepts the connection attempt.
        ws = await connect_with_profile(
            cp_id, new_security_profile,
            client_cert=new_client_cert, client_key=new_client_key,
        )
        time.sleep(0.5)
        assert ws.open, "CSMS should accept connection with new security profile"

        # 9. Execute Reusable State Booted. The station boots after the ResetRequest of step 5: reason RemoteReset
        #    (B01.FR.09). On security profile 3 it sends its serialNumber, the CN of the renewed certificate
        #    (B01.FR.11, B01.FR.12).
        cp = TziChargePoint(cp_id, ws)
        start_task = asyncio.create_task(cp.start())
        await booted(cp)

        await cp.stop_when_quiet(start_task)
        await ws.close()

        # 10. The Test System reconnects to the CSMS using the original NetworkProfile, containing the lower security
        #     profile. The station connects once.
        # 11. The CSMS shall not accept the connection attempt: it rejects the TLS handshake, or the HTTP request to
        #     establish the WebSocket connection (an HTTP error status, or the connection closed).
        try:
            ws_old = await connect_with_profile(cp_id, initial_security_profile, attempts=1)
        except (InvalidHandshake, OSError) as refusal:
            logging.info(f"CSMS correctly rejected connection with old security profile "
                         f"{initial_security_profile}: {refusal!r}")
        else:
            await ws_old.close()
            pytest.fail(f"CSMS should NOT accept connection with old security profile {initial_security_profile}")

        # 12. The Test System reconnects to the CSMS using the new NetworkProfile, containing the upgraded security
        #     profile <Configured securityProfile + 1>.
        # 13. The CSMS accepts the connection attempt.
        ws_final = await connect_with_profile(
            cp_id, new_security_profile,
            client_cert=new_client_cert, client_key=new_client_key,
        )
        time.sleep(0.5)
        # Post scenario validation: the Test System and the CSMS are connected.
        assert ws_final.open, (
            f"CSMS should accept connection with upgraded security profile {new_security_profile}"
        )
        await ws_final.close()
    finally:
        # Clean up temp certificate files from memory state
        if new_client_cert:
            os.unlink(new_client_cert)
        if new_client_key:
            os.unlink(new_client_key)
