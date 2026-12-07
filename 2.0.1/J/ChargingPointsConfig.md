# Charging Points Configuration - J (Meter Values)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 9 tests of block J play a Charging Station against your CSMS: clock-aligned meter values (J01) and sampled meter
values (J02), without a transaction, during one, at its start and at its end, and signed.
[CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup of your CSMS, and
[docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the tests of block J use of it.
Each test's docstring lists its settings, and `TC_J_<nn>_CSMS.mermaid` next to it shows its messages.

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
(default 1). The transactions run on EVSE `CONFIGURED_EVSE_ID` (default 1).

- TC_J_01 sends clock-aligned meter values for evseId 0, the main meter, and for every EVSE.
- TC_J_02 sends them for evseId 0 and every idle EVSE, and those of the EVSE of the transaction in TransactionEvents.

## ID tokens

| Token | Type | Status at the CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | TC_J_02, TC_J_03, TC_J_04, TC_J_08, TC_J_09, TC_J_10, TC_J_11 |

These tests check that the CSMS answers the token Accepted in the Reusable State Authorized, and TC_J_03, TC_J_04,
TC_J_10 and TC_J_11 in StopAuthorized as well.

## Settings of the block

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | `<Configured valid_idtoken_idtoken>`, `<Configured valid_idtoken_type>`: the idToken of the Authorized and StopAuthorized states | TC_J_02, TC_J_03, TC_J_04, TC_J_08, TC_J_09, TC_J_10, TC_J_11 |
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the transaction | All tests except TC_J_01 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: the connector of the transaction | All tests except TC_J_01 |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The EVSEs of the station, 1 to this number | TC_J_01, TC_J_02 |
| `CLOCK_ALIGNED_METER_VALUES_INTERVAL` | `1` | `<Configured clock-aligned Meter Values interval>`, in seconds | TC_J_01, TC_J_02 |
| `SAMPLED_METER_VALUES_INTERVAL` | `1` | `<Configured sampled Meter Values interval>`, in seconds | TC_J_09 |
| `TX_ENDED_METER_VALUES_INTERVAL` | `1` | `<configured clock-aligned Tx ended Meter Values interval>`, in seconds: the clock-aligned interval of the readings in the Ended event, at most `TRANSACTION_DURATION` for clock-aligned moments to fall in the transaction (TC_J_03, TC_J_04); or the interval of its sampled readings (TC_J_10, TC_J_11) | TC_J_03, TC_J_04, TC_J_10, TC_J_11 |
| `TRANSACTION_DURATION` | `5` | `<Configured transaction duration>`, in seconds: how long TC_J_02 sends meter values, and how long StopAuthorized waits in the others | TC_J_02, TC_J_03, TC_J_04, TC_J_10, TC_J_11 |

The general run settings, such as `CSMS_CLOSE_QUIET`, are in the
[settings reference](../../CSMS_SETUP.md#reference-all-settings).

## Signed meter values

TC_J_04 and TC_J_11 send each reading of their Ended event with a signedMeterValue: OCMF data, signed with ECDSA
(`ECDSA-secp256r1-SHA256`) by a key of the station's meter that the test makes for the run. Each signedMeterValue
carries the meter's public key. No setting configures the key, so your CSMS cannot know it in advance.

## Trigger API

The tests of block J do not use the trigger API: the station sends every message itself.

## Boots and changes at the CSMS

- No test of block J boots the station: none of their test cases has a boot step.
- No test changes what step 10 of the setup restores. The tests need `CP201_SP1` as step 3 registers it: restore
  it first after TC_A_09 or TC_A_10, which change its password, or TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1,
  which upgrades it to security profile 2.
- TC_J_02, TC_J_07, TC_J_08 and TC_J_09 end while their transaction runs. The station ends it at the end of the test,
  and reports its connector Available (step 9).
