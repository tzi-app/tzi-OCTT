# Charging Points Configuration - H (Reservation)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 9 tests of block H play a Charging Station against your CSMS: reservations of a specific EVSE, of an unspecified
EVSE and of a connector type, their end, their cancellation and their removal (H01–H04).
[CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup of your CSMS, and
[docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the tests of block H use of it.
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
(default 1), of type `CONFIGURED_CONNECTOR_TYPE` (default `cType2`). The tests reserve EVSE `CONFIGURED_EVSE_ID`
(default 1), or leave the EVSE to the station.

- TC_H_08 reports the connector Reserved only when the station has one EVSE.
- TC_H_14 asks for one reservation per EVSE, and then reports the connector of every EVSE Reserved.

## ID tokens

| Token | Type | Status at the CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | All tests of the block |
| `GROUP001` | Central | Accepted (the group token) | – | `GROUP_ID` | TC_H_19 |

Every test except TC_H_22 checks that the ReserveNowRequest has this idToken. TC_H_19 asks for a reservation with the
groupIdToken `GROUP001`, of type Central, and checks that the request has a groupIdToken.

## Settings of the block

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | `<Configured valid_idtoken_idtoken>`, `<Configured valid_idtoken_type>`: the idToken of the reservation | All tests of the block |
| `GROUP_ID` | `GROUP001` | The groupIdToken of the reservation | TC_H_19 |
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the reservation, or whose connector the station reports | All tests except TC_H_14 |
| `CONFIGURED_CONNECTOR_ID` | `1` | The connector of each EVSE, which the station reports | All tests except TC_H_22 |
| `CONFIGURED_CONNECTOR_TYPE` | `cType2` | `<Configured connectorType>`: the connectorType of the reservation | TC_H_15 |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The number of EVSEs of the station | TC_H_08, TC_H_14 |
| `TRANSACTION_DURATION` | `5` | `<configured transaction duration>`: how long the reservation lasts. The test checks the expiryDateTime within `max(10, TRANSACTION_DURATION)` seconds | TC_H_07 |

The general run settings, such as `CSMS_TRIGGER_ADDRESS` and `CSMS_ACTION_TIMEOUT`, are in the
[settings reference](../../CSMS_SETUP.md#reference-all-settings).

## Trigger API

The tests make your CSMS send its ReserveNowRequests and its CancelReservationRequest through the trigger API, under
`/api/octt/2.0.1/<station ID>/` ([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). Every body has the
idToken `VALID_ID_TOKEN`.

| Test | Endpoint | Body | The station answers |
|---|---|---|---|
| TC_H_01 | `call/ReserveNow` | id 1, expiryDateTime in 300 seconds, evseId `CONFIGURED_EVSE_ID` | Accepted |
| TC_H_07 | `call/ReserveNow` | id 1, expiryDateTime in `TRANSACTION_DURATION` seconds, evseId `CONFIGURED_EVSE_ID` | Accepted |
| TC_H_08 | `call/ReserveNow` | id 1, expiryDateTime in 60 seconds, no evseId | Accepted |
| TC_H_14 | `call/ReserveNow`, once per EVSE | ids 1 to `CONFIGURED_NUMBER_OF_EVSES`, expiryDateTime in 60 seconds, no evseId | Accepted |
| TC_H_15 | `call/ReserveNow` | id 1, expiryDateTime in 60 seconds, connectorType `CONFIGURED_CONNECTOR_TYPE`, no evseId | Accepted |
| TC_H_17 | `call/ReserveNow` | id 1, expiryDateTime in 300 seconds, evseId `CONFIGURED_EVSE_ID` | Accepted |
| TC_H_17 | `call/CancelReservation` | reservationId: the id of the ReserveNowRequest | Accepted |
| TC_H_19 | `call/ReserveNow` | id 1, expiryDateTime in 60 seconds, evseId `CONFIGURED_EVSE_ID`, groupIdToken `GROUP_ID` of type Central | Accepted |
| TC_H_20 | `call/ReserveNow` | id 1, expiryDateTime in 300 seconds, evseId `CONFIGURED_EVSE_ID` | Accepted |
| TC_H_22 | `call/ReserveNow` | id 1, expiryDateTime in 60 seconds, evseId `CONFIGURED_EVSE_ID` | Rejected: the station is configured to reject reservations |

## Boots and changes at the CSMS

- No test of block H boots the station: none of their test cases has a boot step.
- No test changes what step 10 of the setup restores. The tests need `CP201_SP1` as step 3 registers it: restore
  it first after TC_A_09 or TC_A_10, which change its password, or TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1,
  which upgrades it to security profile 2.
- The reservations of TC_H_01, TC_H_08, TC_H_14, TC_H_15 and TC_H_19 stay at your CSMS until their expiryDateTime:
  their test cases do not end them. The station reports its connectors Available at the end of each test (step 9).
  TC_H_07 reports its reservation Expired, TC_H_17 has your CSMS cancel it, and TC_H_20 reports it Removed
  (ReservationStatusUpdateRequest).
