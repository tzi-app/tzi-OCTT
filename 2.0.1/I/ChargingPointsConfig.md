# Charging Points Configuration - Test Set I (Tariff and Cost)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

What the 2 tests of block I (TC_I_01 and TC_I_02) read and do. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the
setup of your CSMS, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has the same requirements as data. Every
setting has a default in `pytest.ini`, and an environment variable of the same name overrides it.

## Station

Both tests of block I use one station. Register it as in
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

## EVSE and connectors

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the transaction | TC_I_01, TC_I_02 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: its connector, the configured connector of TC_I_02 | TC_I_01, TC_I_02 |

## ID tokens

Add this token as in [step 4 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-4--add-the-id-tokens).

| Token setting | Type setting | Default | Status at the CSMS | Group | Tests |
|---|---|---|---|---|---|
| `VALID_ID_TOKEN` | `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | Accepted | `GROUP001` | TC_I_01, TC_I_02: the authorization of the transaction, and its StopAuthorized event in TC_I_02 |

## Tariff

Give the station an energy-based tariff, a price per kWh, as in
[step 5 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-5--configure-a-tariff-block-i) (the Memory State of TC_I_02).

- **TC_I_01.** After each of its two periodic meter values, 1000 Wh and then 2000 Wh, your CSMS reports the running
  cost: as `totalCost` in the TransactionEventResponse, or with a CostUpdatedRequest that has the transactionId of the
  transaction. The transaction has no `Transaction.Begin` meter value.
- **TC_I_02.** The TransactionEventResponse to the Ended event has `totalCost`. The meter reads 1000 Wh at
  `Transaction.Begin` and 6000 Wh at `Transaction.End`.

## Settings of block I

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `SAMPLED_METER_VALUES_INTERVAL` | `1` | `<Configured sampled Meter Values interval>`, in seconds: the time between the periodic meter values, and between their timestamps | TC_I_01 |
| `TRANSACTION_DURATION` | `5` | `<Configured Transaction Duration>`, in seconds: the wait of the Reusable State StopAuthorized | TC_I_02 |

## Trigger API

The tests of block I call no endpoint of the trigger API
([step 7 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)).

## Boots, and what step 10 restores

No test of block I boots the station, and none leaves a change that
[step 10 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) restores.
