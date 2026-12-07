# Charging Points Configuration - G (Availability)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 10 tests of block G play a Charging Station against your CSMS: change availability of an EVSE, a connector or the
whole station (G03, G04), and a connector status notification (G05). [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the
setup of your CSMS, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the
tests of block G use of it. Each test's docstring lists its settings, and the `.mermaid` file next to it shows its
messages.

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
(default 1). The tests use EVSE `CONFIGURED_EVSE_ID` (default 1). TC_G_05 and TC_G_06 report the connector of every
EVSE; in TC_G_14 the connectors of the other EVSEs are the unoccupied ones.

## ID tokens

| Token | Type | Status at the CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | TC_G_11, TC_G_14, TC_G_17 |

These tests check that the CSMS answers the token Accepted in the Reusable States Authorized and StopAuthorized.

## Settings of the block

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | `<Configured valid_idtoken_idtoken>`, `<Configured valid_idtoken_type>`: the idToken of the Authorized and StopAuthorized states | TC_G_11, TC_G_14, TC_G_17 |
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the ChangeAvailabilityRequest, of the transaction, or of the connector whose lock fails | TC_G_03, TC_G_04, TC_G_07, TC_G_08, TC_G_11, TC_G_14, TC_G_17, TC_G_20 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: the connector of each EVSE, which the station reports | All tests of the block |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The EVSEs of the station, 1 to this number | TC_G_05, TC_G_06, TC_G_14 |
| `TRANSACTION_DURATION` | `5` | `<Configured Transaction Duration>`, which StopAuthorized waits | TC_G_11, TC_G_14, TC_G_17 |

The general run settings, such as `CSMS_TRIGGER_ADDRESS` and `CSMS_ACTION_TIMEOUT`, are in the
[settings reference](../../CSMS_SETUP.md#reference-all-settings).

## Trigger API

The tests make your CSMS send its ChangeAvailabilityRequests through the trigger API, with
`/api/octt/2.0.1/<station ID>/call/ChangeAvailability` ([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)).
TC_G_20 does not use the trigger API.

| Test | Body | The station answers |
|---|---|---|
| TC_G_03 | operationalStatus Inoperative, evse.id `CONFIGURED_EVSE_ID` (Reusable State Unavailable) | Accepted |
| TC_G_04 | operationalStatus Operative, evse.id `CONFIGURED_EVSE_ID` | Accepted |
| TC_G_05 | operationalStatus Inoperative, no evse | Accepted |
| TC_G_06 | operationalStatus Inoperative, no evse (the Before state); then Operative, no evse | Accepted |
| TC_G_07 | operationalStatus Inoperative, evse.id `CONFIGURED_EVSE_ID`, evse.connectorId `CONFIGURED_CONNECTOR_ID` | Accepted |
| TC_G_08 | operationalStatus Operative, evse.id `CONFIGURED_EVSE_ID`, evse.connectorId `CONFIGURED_CONNECTOR_ID` | Accepted |
| TC_G_11 | operationalStatus Inoperative, evse.id `CONFIGURED_EVSE_ID` | Scheduled: a transaction runs |
| TC_G_14 | operationalStatus Inoperative, no evse | Scheduled: a transaction runs |
| TC_G_17 | operationalStatus Inoperative, evse.id `CONFIGURED_EVSE_ID`, evse.connectorId `CONFIGURED_CONNECTOR_ID` | Scheduled: a transaction runs |

## Boots and changes at the CSMS

- No test of block G boots the station: none of their test cases has a boot step.
- No test changes what step 10 of the setup restores. The tests need `CP201_SP1` as step 3 registers it: restore
  it first after TC_A_09 or TC_A_10, which change its password, or TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1,
  which upgrades it to security profile 2.
- TC_G_03, TC_G_05, TC_G_07, TC_G_11, TC_G_14 and TC_G_17 end after your CSMS has set the EVSE, the station or the
  connector Inoperative, and do not set it back. The station reports its connectors Available at the end of each
  test (step 9), but a CSMS that keeps the availability it set still has them Inoperative.
