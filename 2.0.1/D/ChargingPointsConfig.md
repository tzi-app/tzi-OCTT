# Charging Points Configuration - Test Set D (Local Authorization List Management)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

What the 6 tests of block D (TC_D_01 to TC_D_09) read and do. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the
setup of your CSMS, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has the same requirements as data. Every
setting has a default in `pytest.ini`, and an environment variable of the same name overrides it.

## Station

All tests of block D use one station. Register it as in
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

The tests of block D send no EVSE or connector messages, and read no EVSE or connector settings.

## ID tokens

The tests ask your CSMS for a Local Authorization List with these two tokens. They are tokens that your CSMS knows: a
Local Authorization List holds idTokens as the CSMS manages them (C13). Add them as in
[step 4 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-4--add-the-id-tokens).

| Token setting | Type setting | Default | Status at the CSMS | Group | Tests |
|---|---|---|---|---|---|
| `VALID_ID_TOKEN` | `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | Accepted | `GROUP001` | TC_D_01, TC_D_02, TC_D_03 |
| `VALID_ID_TOKEN_2` | `VALID_ID_TOKEN_TYPE_2` | `100000C39B`, `Central` | Accepted | `GROUP001` | TC_D_01, TC_D_02, TC_D_03 |

TC_D_01 and TC_D_02 ask for both tokens with idTokenInfo status Accepted. TC_D_03 asks for them without idTokenInfo,
which removes them from the station's list (D01.FR.17).

## Settings of block D

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `LOCAL_LIST_VERSION` | `1` | The versionNumber of the station's Local Authorization List, which it answers to a GetLocalListVersionRequest: `<Configured versionNumber>` in TC_D_08. The differential lists of TC_D_02 and TC_D_03 need a higher versionNumber | TC_D_01, TC_D_02, TC_D_03, TC_D_04, TC_D_08 |

In TC_D_09 the station has no list: it answers versionNumber 0.

## Trigger API

The tests call these endpoints, under `/api/octt/2.0.1/{stationId}/` at `CSMS_TRIGGER_ADDRESS`.
[Step 7 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api) describes them.

| Endpoint | Body | Tests |
|---|---|---|
| `call/SendLocalList` | `{"versionNumber": ..., "updateType": ..., "localAuthorizationList": [...]}` | TC_D_01 (Full, both tokens), TC_D_02 (Differential, both tokens), TC_D_03 (Differential, both tokens without idTokenInfo), TC_D_04 (Full, without `localAuthorizationList`) |
| `call/GetLocalListVersion` | `{}` | TC_D_02 (before its SendLocalList call), TC_D_08, TC_D_09 |

The versionNumber of each SendLocalList call is higher than any that the tests asked for before, also in an earlier
run: the seconds since 1970 (`utils.new_local_list_version`). A CSMS may refuse to send a list whose versionNumber is
not higher than that of the station's list, which the station would reject as a differential update (D01.FR.19).

## Boots, and what step 10 restores

No test of block D boots the station, and none leaves a change that
[step 10 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) restores.
