# Charging Points Configuration - Test Set P (Data Transfer)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

What the 2 tests of block P (TC_P_02 and TC_P_03) read and do. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the
setup of your CSMS, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has the same requirements as data. Every
setting has a default in `pytest.ini`, and an environment variable of the same name overrides it.

## Station

Both tests of block P use one station. Register it as in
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
| `CONFIGURED_EVSE_ID` | `1` | The EVSE of the StatusNotificationRequest and of the TransactionEventRequest | TC_P_03 |
| `CONFIGURED_CONNECTOR_ID` | `1` | Its connector, in both messages | TC_P_03 |

## ID tokens

The tests of block P use no ID token.

## Settings of block P

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CONFIGURED_VENDOR_ID` | `tzi.app` | `<Configured vendorId>` of the DataTransferRequest | TC_P_02 |
| `CONFIGURED_MESSAGE_ID` | `TestMessage` | `<Configured messageId>` of the DataTransferRequest | TC_P_02 |

- **TC_P_02.** Your CSMS answers this vendorId and messageId with UnknownVendorId, UnknownMessageId or Rejected: it
  has no vendor-specific implementation for them.
- **TC_P_03.** The test sets the customData of both messages itself: `{"vendorId": "tzi.app", "customKey":
  "custom_value"}`. Your CSMS accepts the StatusNotificationRequest with it, and the TransactionEventRequest with it at
  the top level and in `transactionInfo`. The TransactionEventRequest starts a transaction (eventType Started, an EV
  that is plugged in).

## Trigger API

The tests of block P call no endpoint of the trigger API
([step 7 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)).

## Boots, and what step 10 restores

No test of block P boots the station, and none leaves a change that
[step 10 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) restores.
