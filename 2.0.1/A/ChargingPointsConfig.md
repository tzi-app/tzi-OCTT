# Charging Points Configuration - Test Set A (Security)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

What the 14 tests of block A (TC_A_01 to TC_A_19) read and do. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the
setup of your CSMS, steps 2 and 3 above all, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has the same
requirements as data. Every setting has a default in `pytest.ini`, and an environment variable of the same name
overrides it.

## Stations

Block A uses the three 2.0.1 stations, one for each security profile. Register them as in
[step 3 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-3--register-the-charging-stations), each with its own security
profile only: the tests check that your CSMS refuses the others.

| Station setting | Default identity | Security profile | Authenticates with | Address | Tests |
|---|---|---|---|---|---|
| `CP201_SP1` | `CP201_SP1` | 1: HTTP Basic Auth | Its identity and `BASIC_AUTH_CP_PASSWORD` (`test1234test1234`) | `CSMS_ADDRESS_SP1` | TC_A_01, TC_A_02, TC_A_03, TC_A_09, TC_A_10; TC_A_19 when `CONFIGURED_SECURITY_PROFILE` is 1 |
| `CP201_SP2` | `CP202_SP2` | 2: TLS and HTTP Basic Auth | Its identity and `BASIC_AUTH_CP_PASSWORD` | `CSMS_ADDRESS_SP2` | TC_A_04 and TC_A_06 (their profile 2 run); TC_A_19 when `CONFIGURED_SECURITY_PROFILE` is 2, the default |
| `CP201_SP3` | `CP202_SP3` | 3: TLS with a client certificate | `TLS_CLIENT_CERT` and `TLS_CLIENT_KEY` (`certs/client.pem`, `certs/client.key`) | `CSMS_ADDRESS_SP3` | TC_A_04 and TC_A_06 (their profile 3 run), TC_A_07, TC_A_08, TC_A_11, TC_A_12, TC_A_13, TC_A_14 |

- **Addresses.** A station connects at `<address>/<station identity>`, with the WebSocket subprotocol `ocpp2.0.1`, at
  the address of the security profile it connects with. An empty `CSMS_ADDRESS_SP1`, `CSMS_ADDRESS_SP2` or
  `CSMS_ADDRESS_SP3` is `CSMS_ADDRESS`, by default `wss://localhost:9000`
  ([step 8](../../CSMS_SETUP.md#step-8--point-tzi-octt-at-your-csms)).
- **TLS.** At a `wss://` address the station verifies your server certificate with `TLS_CA_CERT` (`certs/ca.pem`), and
  checks that its CN is the host name. Security profile 1 has no TLS in OCPP: its station uses TLS only at a `wss://`
  address. TC_A_04 and TC_A_07 check the four TLS 1.2 cipher suites of A00.FR.318 and A00.FR.421, two of which need an
  EC and two an RSA server certificate, and TC_A_06 checks that your CSMS terminates a handshake below TLS 1.2
  ([step 2](../../CSMS_SETUP.md#step-2--set-up-tls-on-your-csms)).
- **Serial number.** The CN of `TLS_CLIENT_CERT`, `CP_1`, is the station's serial number. The station sends it as
  `chargingStation.serialNumber` when it boots on security profile 3 (TC_A_04, TC_A_06, TC_A_07, TC_A_08, and TC_A_19
  after an upgrade from profile 2). It is also the CN of the CSRs of TC_A_11, TC_A_13, TC_A_14 and TC_A_19 (its
  renewal from profile 2). The CSR of TC_A_12 has the station identity as its CN, for the station's SeccId.
- **Certificates that your CSMS signs.** TC_A_11, TC_A_13 and TC_A_19 reconnect with the certificate that your CSMS
  signed in the test. In TC_A_11 and TC_A_19 it is signed by the configured CSMS Root certificate, `TLS_CA_CERT`. In
  TC_A_13 it is the combined certificate, which leads to the configured V2G certificate chain: trust its root,
  `CONFIGURED_V2G_ROOT_CERT`, for client certificates too. Part 6 has no TC_A_13: its docstring describes it from the
  specification.
- **Upgrade.** TC_A_19 upgrades its station by one security profile: `CP202_SP2` to profile 3, or `CP201_SP1` to profile
  2 when `CONFIGURED_SECURITY_PROFILE` is 1. Your CSMS then refuses the old profile from that station by itself
  (A05.FR.07): no trigger API call tells it.

## EVSE and connectors

The tests that boot the station report each connector as Available: connector `CONFIGURED_CONNECTOR_ID` of the EVSEs 1
to `CONFIGURED_NUMBER_OF_EVSES`. Block A uses no ID tokens.

## Settings of block A

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CSMS_ADDRESS_SP2_RSA`, `CSMS_ADDRESS_SP3_RSA` | Empty: the address of the profile | Where your CSMS serves its RSA server certificate for security profile 2 or 3: the handshakes with the two TLS_RSA cipher suites go there | TC_A_04 (both), TC_A_07 (`CSMS_ADDRESS_SP3_RSA`) |
| `TLS_CA_CERT` | `certs/ca.pem` | The CA certificate that the station verifies your server certificate with. Also the configured CSMS Root certificate, which signs the renewed Charging Station certificate | All tests at a `wss://` address; TC_A_11, TC_A_19 (the renewed certificate) |
| `TLS_CLIENT_CERT`, `TLS_CLIENT_KEY` | `certs/client.pem`, `certs/client.key` | The client certificate of security profile 3, CN `CP_1` | TC_A_04, TC_A_06, TC_A_07, TC_A_08, TC_A_11, TC_A_12, TC_A_13, TC_A_14; TC_A_19 reads only the CN |
| `TLS_INVALID_CLIENT_CERT`, `TLS_INVALID_CLIENT_KEY` | `certs/invalid_client.pem`, `certs/invalid_client.key` | The configured invalid client certificate, self-signed: your CSMS terminates the connection | TC_A_08 |
| `CONFIGURED_CSR_COUNTRY`, `CONFIGURED_CSR_ORGANIZATION`, `CONFIGURED_CSR_ORGANIZATIONAL_UNIT` | `NL`, `TZI Test`, `OCTT` | The C, O and OU of the station's CSRs. A CSMS that checks the O against the organization it knows for the station (A00.FR.509) needs the same | TC_A_11, TC_A_12, TC_A_13, TC_A_14, TC_A_19 |
| `CONFIGURED_V2G_ROOT_CERT` | `certs/v2g_root_ca.pem` | The root of the configured V2G certificate chain, which the V2G certificate that your CSMS signs leads to ([step 6](../../CSMS_SETUP.md#step-6--set-up-iso-15118-contract-certificates-and-ocsp)) | TC_A_12, TC_A_13 |
| `CONFIGURED_V2G_SUB_CA_CERTS` | `certs/contract_sub_ca.pem` | The sub-CA certificates of that chain that your CSMS does not send in the certificateChain, comma separated: empty when it sends them all | TC_A_12, TC_A_13 |
| `CONFIGURED_SECURITY_PROFILE` | `2` | `<Configured securityProfile>`: the profile that the station upgrades from, 1 or 2. Another value skips the test | TC_A_19 |
| `CONFIGURED_CONFIGURATION_SLOT` | `1` | The configurationSlot of the new network connection profile | TC_A_19 |
| `CONFIGURED_MESSAGE_TIMEOUT` | `30` | `<Configured messageTimeout>` of the new network connection profile | TC_A_19 |
| `CONFIGURED_OCPP_INTERFACE` | `Wired0` | `<Configured ocppInterface>` of the new network connection profile | TC_A_19 |
| `CONFIGURED_NUMBER_OF_EVSES`, `CONFIGURED_CONNECTOR_ID` | `1`, `1` | The connectors that a boot reports | TC_A_01, TC_A_04, TC_A_06, TC_A_07, TC_A_08, TC_A_09, TC_A_10, TC_A_19 |

The "Configuration (tzi-OCTT settings)" block of each test's docstring lists the settings that the test reads.

## Trigger API

The tests call these endpoints at `CSMS_TRIGGER_ADDRESS`: under `/api/octt/2.0.1/{stationId}/`, and
`set-basic-auth-password` under `/api/octt/`.
[Step 7 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api) describes them.

| Endpoint | Body | Tests |
|---|---|---|
| `update-basic-auth-password` | None | TC_A_09, TC_A_10: your CSMS sets a new Basic Auth password on the station (`SecurityCtrlr.BasicAuthPassword`) |
| `set-basic-auth-password` | `{"station_id": ..., "password": ...}` | TC_A_09, TC_A_10, at their end: `BASIC_AUTH_CP_PASSWORD` again for `CP201_SP1`. No OCPP message |
| `trigger-message` | `{"requestedMessage": ...}` | `SignChargingStationCertificate`: TC_A_11 and TC_A_19 (Reusable State RenewChargingStationCertificate, in TC_A_19 only when `CONFIGURED_SECURITY_PROFILE` is 2), TC_A_14. `SignV2GCertificate`: TC_A_12. `SignCombinedCertificate`: TC_A_13 |
| `call/SetNetworkProfile` | `{"configurationSlot": ..., "connectionData": {...}}` | TC_A_19: securityProfile one higher, `ocppCsmsUrl` the address of that profile |
| `call/SetVariables` | `{"setVariableData": [...]}` | TC_A_19: `OCPPCommCtrlr.NetworkConfigurationPriority` with the configurationSlot of the new profile |
| `call/Reset` | `{"type": "Immediate"}` | TC_A_19 |

TC_A_01 to TC_A_08 call no endpoint.

## Boots, and what step 10 restores

- **Boots.** TC_A_01, TC_A_04, TC_A_06, TC_A_07, TC_A_08, TC_A_09, TC_A_10 and TC_A_19 (Reusable State Booted) boot the
  station, as their test cases do. TC_A_19 boots with reason RemoteReset, after its reset. The other tests connect
  without a boot.
- **Left at the CSMS.** TC_A_09 changes the Basic Auth password of `CP201_SP1`, and TC_A_10 asks for a change that the
  station rejects. Both set `BASIC_AUTH_CP_PASSWORD` again at their end, through `set-basic-auth-password`. TC_A_19
  leaves `CP202_SP2` at security profile 3, or `CP201_SP1` at profile 2 when `CONFIGURED_SECURITY_PROFILE` is 1.
  Before a rerun, restore the password and the security profiles as
  [step 10 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) says.
