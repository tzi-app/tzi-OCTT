# Charging Points Configuration - F (Remote Control)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 15 tests of block F play a Charging Station against your CSMS: remote start (F01, F02), remote unlock (F05) and
trigger message (F06). [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup of your CSMS, and
[docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the tests of block F use of it.
Each test's docstring lists its settings, and the `.mermaid` file next to it shows its messages.

## Station

Every test connects as one station, registered as step 3 of the setup describes:

| Setting | Default | What it is |
|---|---|---|
| `CP201_SP1` | `CP201_SP1` | The station ID. Security profile 1: Basic Auth, with the station ID as username |
| `BASIC_AUTH_CP_PASSWORD` | `test1234test1234` | The station's Basic Auth password |
| `CSMS_ADDRESS` | `wss://localhost:9000` | The address of the CSMS |
| `CSMS_ADDRESS_SP1` | empty: `CSMS_ADDRESS` | The address of security profile 1. The station connects at `<address>/<station ID>` |
| `TLS_CA_CERT` | `certs/ca.pem` | At a `wss://` address, the CA certificate that verifies the CSMS's server certificate |

- The WebSocket subprotocol is `ocpp2.0.1`.
- The station has no client certificate: security profile 1 does not use one. At a `ws://` address it connects
  without TLS.

## EVSE and connector

The station has `CONFIGURED_NUMBER_OF_EVSES` EVSEs (default 1), each with connector `CONFIGURED_CONNECTOR_ID`
(default 1). The tests use EVSE `CONFIGURED_EVSE_ID` (default 1). TC_F_12 sends a MeterValuesRequest for each EVSE.

## ID tokens

| Token | Type | Status at the CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | TC_F_01–04, TC_F_13, TC_F_14 |

TC_F_02 checks that the CSMS authorizes the token (AuthorizeResponse Accepted). TC_F_13 and TC_F_14 check it in the
Reusable State Authorized of their Before state.

## Settings of the block

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | `<Configured valid_idtoken_idtoken>`, `<Configured valid_idtoken_type>`: the idToken of the remote start, or of the Authorized state | TC_F_01–04, TC_F_13, TC_F_14 |
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the transaction, of the request asked for, or of the status report | TC_F_01–04, TC_F_06, TC_F_11, TC_F_13, TC_F_14, TC_F_23, TC_F_24 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: the connector of the transaction, of the request asked for, or of the status report | TC_F_01–04, TC_F_06, TC_F_13, TC_F_14, TC_F_23, TC_F_24 |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The EVSEs of the station, 1 to this number | TC_F_12 |
| `TRANSACTION_DURATION` | `5` | `<Configured Transaction Duration>`: the seconds before the station ends the transaction with EVConnectTimeout | TC_F_04 |

The general run settings, such as `CSMS_TRIGGER_ADDRESS` and `CSMS_ACTION_TIMEOUT`, are in the
[settings reference](../../CSMS_SETUP.md#reference-all-settings).

## Trigger API

Every test asks your CSMS for its request through the trigger API, under `/api/octt/2.0.1/<station ID>/`
([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). TC_F_01–04 do so as their Manual Action; the test
cases of the others have none.

| Test | Endpoint | Body |
|---|---|---|
| TC_F_01, TC_F_02, TC_F_03, TC_F_04 | `call/RequestStartTransaction` | idToken `VALID_ID_TOKEN`, remoteStartId 1, evseId `CONFIGURED_EVSE_ID` |
| TC_F_06 | `call/UnlockConnector` | evseId `CONFIGURED_EVSE_ID`, connectorId `CONFIGURED_CONNECTOR_ID` |
| TC_F_11 | `call/TriggerMessage` | requestedMessage MeterValues, evse.id `CONFIGURED_EVSE_ID` |
| TC_F_12 | `call/TriggerMessage` | requestedMessage MeterValues |
| TC_F_13 | `call/TriggerMessage` | requestedMessage TransactionEvent, evse.id `CONFIGURED_EVSE_ID` |
| TC_F_14 | `call/TriggerMessage` | requestedMessage TransactionEvent |
| TC_F_15 | `call/TriggerMessage` | requestedMessage LogStatusNotification |
| TC_F_18 | `call/TriggerMessage` | requestedMessage FirmwareStatusNotification |
| TC_F_20 | `call/TriggerMessage` | requestedMessage Heartbeat |
| TC_F_23, TC_F_24 | `call/TriggerMessage` | requestedMessage StatusNotification, evse.id `CONFIGURED_EVSE_ID`, evse.connectorId `CONFIGURED_CONNECTOR_ID` |
| TC_F_27 | `call/TriggerMessage` | requestedMessage PublishFirmwareStatusNotification, which the station answers NotImplemented |

TC_F_23 and TC_F_24 also check that the TriggerMessageRequest has the connectorId: the CSMS SHALL set it for a
StatusNotification (F06.FR.13).

## Boots and changes at the CSMS

- No test of block F boots the station: none of their test cases has a boot step.
- No test changes what step 10 of the setup restores. The tests need `CP201_SP1` as step 3 registers it: restore
  it first after TC_A_09 or TC_A_10, which change its password, or TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1,
  which upgrades it to security profile 2.
- TC_F_01, TC_F_02, TC_F_03, TC_F_13 and TC_F_14 end while their transaction runs. The station ends it at the end of
  the test, and reports its connector Available (step 9).
