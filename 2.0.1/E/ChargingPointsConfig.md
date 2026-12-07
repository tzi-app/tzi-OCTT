# Charging Points Configuration - E (Transactions)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 27 tests of block E play a Charging Station against your CSMS: the start and stop options of a transaction (E01,
E06), local starts (E02, E03), a cable disconnected on the EV side (E10), the status of a transaction (E14) and the
sequence numbers of a new transaction (TC_E_53). [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup of your
CSMS, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the tests of block E
use of it. Each test's docstring lists its settings, and the `.mermaid` file next to it shows its messages.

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
- TC_E_29, TC_E_31 and TC_E_33 close the connection, and connect again `TRANSACTION_DURATION` seconds later with the
  same settings. They then send the TransactionEventRequests that the station queued while it was offline, with
  offline true. TC_E_31 sends the last one first: its Ended event, and then the two events whose seqNo it skipped.

## EVSE and connector

The tests use connector `CONFIGURED_CONNECTOR_ID` (default 1) of EVSE `CONFIGURED_EVSE_ID` (default 1): the EVSE of
the transaction, and the connector whose status the station reports (Occupied, Available). TC_E_12 and TC_E_34 use
neither: the transaction of TC_E_12 starts when an EV parks, before it is connected, and TC_E_34 has no transaction.

## ID tokens

| Token | Type | Status at the CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | All tests except TC_E_09, TC_E_12, TC_E_16 and TC_E_34 |
| `AABBCC02` | ISO14443 | Invalid (or unknown) | – | `INVALID_ID_TOKEN`, `INVALID_ID_TOKEN_TYPE` | TC_E_16 |

The tests check that your CSMS answers `AABBCC01` with idTokenInfo.status Accepted: in its AuthorizeResponses, and in
its TransactionEventResponses to the events of the reusable states Authorized and StopAuthorized, and to the Started
events of TC_E_01, TC_E_02, TC_E_10 and TC_E_11. TC_E_16 checks that your CSMS answers `AABBCC02` Invalid or Unknown
in the TransactionEventResponse to its Started event. The station then ends the transaction (Deauthorized).

## Settings of the block

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | `<Configured valid_idtoken_idtoken>`, `<Configured valid_idtoken_type>`: the idToken that authorizes the transaction, and that ends the authorization | All tests except TC_E_09, TC_E_12, TC_E_16 and TC_E_34 |
| `INVALID_ID_TOKEN`, `INVALID_ID_TOKEN_TYPE` | `AABBCC02`, `ISO14443` | `<Configured invalid_idtoken_idtoken>`, `<Configured invalid_idtoken_type>`: the idToken of the Started event, which your CSMS does not accept | TC_E_16 |
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the transaction and of the connector | All tests except TC_E_12 and TC_E_34 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: the connector of the transaction, whose status the station reports | All tests except TC_E_12 and TC_E_34 |
| `TRANSACTION_DURATION` | `5` | `<Configured Transaction Duration>`: the seconds that the reusable states StopAuthorized and EnergyTransferSuspended wait, and that the station is offline in TC_E_29, TC_E_31 and TC_E_33 | TC_E_08, TC_E_14, TC_E_17, TC_E_19, TC_E_20, TC_E_26, TC_E_29, TC_E_31, TC_E_33, TC_E_53 |
| `CONFIGURED_EV_CONNECTION_TIMEOUT` | `5` | `<Configured EV connection timeout>`: the seconds after Authorized before the station ends the transaction with EVConnectTimeout | TC_E_39 |

The general run settings, such as `CSMS_TRIGGER_ADDRESS` and `CSMS_ACTION_TIMEOUT`, are in the
[settings reference](../../CSMS_SETUP.md#reference-all-settings).

## Trigger API

Six tests ask your CSMS for its request through the trigger API, under `/api/octt/2.0.1/<station ID>/`
([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). TC_E_21 does so as its Manual Action. The test
cases of the others have no Manual Action: the CSMS sends the GetTransactionStatusRequest, and the test asks for it.
The other 21 tests do not use the trigger API.

| Test | Endpoint | Body | The station answers |
|---|---|---|---|
| TC_E_21 | `call/RequestStopTransaction` | transactionId: that of the transaction | Accepted, and ends the transaction (RemoteStop) |
| TC_E_29 | `call/GetTransactionStatus` | transactionId: that of the transaction | ongoingIndicator true, messagesInQueue true |
| TC_E_30 | `call/GetTransactionStatus` | transactionId: that of the transaction | ongoingIndicator true, messagesInQueue false |
| TC_E_31 | `call/GetTransactionStatus` | transactionId: that of the transaction | ongoingIndicator false, messagesInQueue true |
| TC_E_33 | `call/GetTransactionStatus` | empty: no transactionId | messagesInQueue true, no ongoingIndicator |
| TC_E_34 | `call/GetTransactionStatus` | empty: no transactionId | messagesInQueue false, no ongoingIndicator |

The tests check that the request has the transactionId of the transaction (TC_E_21, TC_E_29–31), or none
(TC_E_33, TC_E_34).

## Boots and changes at the CSMS

- No test of block E boots the station: none of their test cases has a boot step.
- No test changes what step 10 of the setup restores. The tests need `CP201_SP1` as step 3 registers it: restore
  it first after TC_A_09 or TC_A_10, which change its password, or TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1,
  which upgrades it to security profile 2.
- TC_E_01–04, TC_E_09–12, TC_E_26, TC_E_29, TC_E_30, TC_E_33 and TC_E_38 end while their transaction runs. The
  station ends it at the end of the test, and reports its connector Available when it last reported it Occupied
  (step 9).
