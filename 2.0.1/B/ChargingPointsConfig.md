# Charging Points Configuration - Test Set B (Provisioning)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

What the 22 tests of block B (TC_B_01 to TC_B_58) read and do. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the
setup of your CSMS, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has the same requirements as data. Every
setting has a default in `pytest.ini`, and an environment variable of the same name overrides it.

## Station

All tests of block B use one station. Register it as in
[step 3 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-3--register-the-charging-stations).

| Item | Setting | Default |
|---|---|---|
| Station identity | `CP201_SP1` | `CP201_SP1` |
| OCPP version, WebSocket subprotocol | – | 2.0.1, `ocpp2.0.1` |
| Security profile | – | 1: HTTP Basic Auth, with the station identity as user name |
| Basic Auth password | `BASIC_AUTH_CP_PASSWORD` | `test1234test1234` |
| Client certificate | – | None |
| Address | `CSMS_ADDRESS_SP1`, or `CSMS_ADDRESS` when it is empty | `wss://localhost:9000`: the station connects to `wss://localhost:9000/CP201_SP1` |
| CA certificate, at a `wss://` address | `TLS_CA_CERT` | `certs/ca.pem` |

- TC_B_42 and TC_B_44 have the CSMS send a network connection profile whose `ocppCsmsUrl` is the address of security
  profile `CONFIGURED_SECURITY_PROFILE` (default 2): `CSMS_ADDRESS_SP2`, or `CSMS_ADDRESS` when it is empty. For
  profile 1 or 3 it is `CSMS_ADDRESS_SP1` or `CSMS_ADDRESS_SP3`. The station does not connect there.
- TC_B_58 first offers the subprotocol `ocpp0.1` alone. Your CSMS completes that handshake without a subprotocol and
  closes the connection (Part 4, 3.2). It then offers `ocpp0.1,ocpp2.0.1`, and your CSMS selects `ocpp2.0.1`.

## EVSE and connectors

The station has the EVSEs 1 to `CONFIGURED_NUMBER_OF_EVSES`, each with connector `CONFIGURED_CONNECTOR_ID`.

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the transactions, and the evseId of the EVSE resets | TC_B_21, TC_B_22, TC_B_25, TC_B_26, TC_B_27 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: the connector of each EVSE | TC_B_01, TC_B_02, TC_B_13, TC_B_20, TC_B_21, TC_B_22, TC_B_26, TC_B_27, TC_B_30, TC_B_31 |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The number of EVSEs: those whose connector a boot reports, and those of the inventories of TC_B_13 and TC_B_14 | TC_B_01, TC_B_02, TC_B_13, TC_B_14, TC_B_20, TC_B_21, TC_B_22, TC_B_30, TC_B_31 |
| `CONFIGURED_CONNECTOR_TYPE` | `cType2` | `Connector.ConnectorType` in the device model | TC_B_13 |
| `CONFIGURED_NUMBER_PHASES` | `3` | `SupplyPhases` of the station, of each EVSE and of each connector, in the device model | TC_B_13 |

TC_B_18 asks for the AvailabilityState of EVSE 1, as its test case does, whatever `CONFIGURED_EVSE_ID` is.

## ID tokens

Add this token as in [step 4 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-4--add-the-id-tokens).

| Token setting | Type setting | Default | Status at the CSMS | Group | Tests |
|---|---|---|---|---|---|
| `VALID_ID_TOKEN` | `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | Accepted | `GROUP001` | TC_B_21, TC_B_22, TC_B_26, TC_B_27: the Reusable State Authorized, and step 3 of TC_B_21 and TC_B_26 |

## Settings of block B

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CONFIGURED_HEARTBEAT_INTERVAL` | `10` | `<Configured heartbeatInterval>`: the seconds that the station waits before its second boot, when the Pending response has interval 0 | TC_B_02 |
| `CONFIGURED_CONFIGURATION_SLOT` | `1` | `<Configured configurationSlot>` of the network connection profile. In the device model: `OCPPCommCtrlr.ActiveNetworkProfile` and `NetworkConfigurationPriority` | TC_B_12, TC_B_13, TC_B_42, TC_B_44 |
| `CONFIGURED_NON_ACTIVE_CONFIGURATION_SLOT` | `2` | The other slot of `OCPPCommCtrlr.NetworkConfigurationPriority` in the device model | TC_B_12, TC_B_13 |
| `CONFIGURED_MESSAGE_TIMEOUT` | `30` | `<Configured messageTimeout>` of the network connection profile. In the device model: `OCPPCommCtrlr.MessageTimeout[Default]` | TC_B_13, TC_B_42, TC_B_44 |
| `CONFIGURED_OCPP_INTERFACE` | `Wired0` | `<Configured ocppInterface>` of the network connection profile | TC_B_42, TC_B_44 |
| `CONFIGURED_SECURITY_PROFILE` | `2` | `<Configured securityProfile>` of the network connection profile. Its `ocppCsmsUrl` is the address of this security profile | TC_B_42, TC_B_44 |
| `CONFIGURED_EV_CONNECTION_TIMEOUT` | `5` | `TxCtrlr.EVConnectionTimeOut` in the device model | TC_B_12, TC_B_13 |
| `SAMPLED_METER_VALUES_INTERVAL` | `1` | `SampledDataCtrlr.TxUpdatedInterval` in the device model | TC_B_12, TC_B_13 |
| `TX_ENDED_METER_VALUES_INTERVAL` | `1` | `SampledDataCtrlr.TxEndedInterval` in the device model | TC_B_12, TC_B_13 |
| `CLOCK_ALIGNED_METER_VALUES_INTERVAL` | `1` | `AlignedDataCtrlr.Interval` and `TxEndedInterval` in the device model | TC_B_12, TC_B_13 |
| `CONFIGURED_CSR_ORGANIZATION` | `TZI Test` | `SecurityCtrlr.OrganizationName` in the device model | TC_B_12, TC_B_13 |

- TC_B_13 reports the whole device model of the station (FullInventory), and TC_B_12 its ReadWrite variables
  (ConfigurationInventory). TC_B_14 reports the AvailabilityState of the station and of each EVSE (SummaryInventory).
- TC_B_42 checks the network connection profile in the SetNetworkProfileRequest. TC_B_44 asks for the same profile, and
  its station answers Failed.

## Trigger API

The tests call these endpoints, under `/api/octt/2.0.1/{stationId}/` at `CSMS_TRIGGER_ADDRESS`.
[Step 7 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api) describes them.

| Endpoint | Body | Tests |
|---|---|---|
| `set-pending-boot` | `{"pending": true}`, `{"pending": false}` | TC_B_02 and TC_B_31: true before step 1, false after step 2. TC_B_30: true before step 1 |
| `get-variables` | `{"getVariableData": [...]}` | TC_B_06, TC_B_07, TC_B_08 (first for its Configuration State, then for the 5 variables of step 1) |
| `set-variables` | `{"setVariableData": [...]}` | TC_B_09, TC_B_10 |
| `call/GetBaseReport` | `{"requestId": 1, "reportBase": ...}` | TC_B_12 (ConfigurationInventory), TC_B_13 (FullInventory), TC_B_14 (SummaryInventory) |
| `call/GetReport` | `{"requestId": ..., "componentCriteria": [...], "componentVariable": [...]}` | TC_B_18: requestId 1 with Problem, then requestId 2 with Available |
| `call/Reset` | `{"type": ...}`, and `"evseId"` for an EVSE | TC_B_20 and TC_B_21 (OnIdle), TC_B_22 (Immediate), TC_B_25 and TC_B_26 (OnIdle, evseId), TC_B_27 (Immediate, evseId) |
| `call/TriggerMessage` | `{"requestedMessage": "BootNotification"}` | TC_B_31 |
| `call/SetNetworkProfile` | `{"configurationSlot": ..., "connectionData": {...}}` | TC_B_42, TC_B_44 |

TC_B_01 and TC_B_58 call no endpoint.

## Boots, and what step 10 restores

- **Boots.** TC_B_01 (Reusable State Booted), TC_B_02, TC_B_20, TC_B_21, TC_B_22, TC_B_30 and TC_B_31 boot the
  station, as their test cases do. The other tests connect without a boot.
- **Reboots.** After a reset of the whole station, the station closes its connection and connects again: with reason
  RemoteReset in TC_B_20 and TC_B_22, and ScheduledReset in TC_B_21, once its transaction has ended. The EVSE resets
  of TC_B_25, TC_B_26 and TC_B_27 do not reboot the station.
- **Left at the CSMS.** TC_B_30 calls `set-pending-boot` with true and never with false: a CSMS that keeps the
  setting goes on answering the station's boots Pending. TC_B_02 and TC_B_31 set it back to false after step 2, but
  not when they fail before that. Before a rerun, restore it as
  [step 10 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) says: no pending boot.
