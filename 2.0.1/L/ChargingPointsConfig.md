# Charging Points Configuration - L Test Suite (Firmware Management)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

Block L has 19 tests of firmware management. The CSMS is the system under test, and the tests play the Charging
Station.

| Use case | Tests |
|---|---|
| L01 Secure Firmware Update | TC_L_01 – TC_L_11, TC_L_13 |
| L03 Publish Firmware | TC_L_17, TC_L_19, TC_L_20, TC_L_24 |
| L04 Unpublish Firmware | TC_L_21, TC_L_22, TC_L_23 |

The setup of the CSMS is in [CSMS_SETUP.md](../../CSMS_SETUP.md), and as data in
[docs/csms_setup.yaml](../../docs/csms_setup.yaml). This page lists the part of it that block L uses.

## Station

Every L test uses the same station, with security profile 1.

| What | Value | Setting (default) |
|---|---|---|
| Station ID | `CP201_SP1` | `CP201_SP1` (`CP201_SP1`) |
| Security profile | 1: Basic Auth | – |
| Basic Auth | The station ID, with the password `test1234test1234` | `BASIC_AUTH_CP_PASSWORD` (`test1234test1234`) |
| Client certificate | None: profile 1 has none | – |
| Address | The address of security profile 1, then `/CP201_SP1`: by default `wss://localhost:9000/CP201_SP1` | `CSMS_ADDRESS_SP1` (empty: `CSMS_ADDRESS`, `wss://localhost:9000`) |
| TLS | At a `wss://` address only. The station checks the CSMS's server certificate with `certs/ca.pem` | `TLS_CA_CERT` (`certs/ca.pem`) |
| Subprotocol | `ocpp2.0.1` | – |

Register the station as [step 3](../../CSMS_SETUP.md#step-3--register-the-charging-stations) describes. OCPP has no
TLS for security profile 1, so `CSMS_ADDRESS_SP1` can also be a `ws://` address
([step 8](../../CSMS_SETUP.md#step-8--point-tzi-octt-at-your-csms)).

## EVSE, connector and ID token

By default the station has one EVSE with one connector.

| Setting | Default | What it is | Read by |
|---|---|---|---|
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the transaction of TC_L_13 | TC_L_13 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: the connector of each EVSE. The tests report it after the boot, and TC_L_13 charges at it | TC_L_01 – TC_L_03, TC_L_09 – TC_L_11, TC_L_13 |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The number of EVSEs. After the boot, the tests report the connector of each one Available. TC_L_13 also reports the connectors of the EVSEs without its transaction Unavailable (step 5): none by default | TC_L_01 – TC_L_03, TC_L_09 – TC_L_11, TC_L_13 |

Only TC_L_13 uses an idToken: its firmware update comes while a transaction is ongoing, which the token starts
(Reusable State Authorized) and stops (StopAuthorized). Add it as
[step 4](../../CSMS_SETUP.md#step-4--add-the-id-tokens) describes.

| idToken | Type | Status at the CSMS | Group | Settings | Used by |
|---|---|---|---|---|---|
| `AABBCC01` | `ISO14443` | Accepted | `GROUP001` | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | TC_L_13 |

The CSMS answers Accepted in the AuthorizeResponse, and in the TransactionEventResponses of Authorized and
StopAuthorized.

## Settings of the block

| Setting | Default | What it is | Read by |
|---|---|---|---|
| `CONFIGURED_FIRMWARE_LOCATION` | `https://firmware.example.com/tzi/firmware-2.1.0.bin` | `<Configured firmware_location>`: the location of the PublishFirmwareRequest that the tests ask the CSMS to send. Step 1 checks it, and TC_L_17 reports it as the published location (step 9) | TC_L_17, TC_L_19, TC_L_20, TC_L_24 |
| `TRANSACTION_DURATION` | `5` | `<configured transaction duration>`, in seconds: the wait before step 7, StopAuthorized | TC_L_13 |

The other values that the tests ask the CSMS to send have no setting:

- `<Configured signingCertificate>` and `<Configured signature>` are made for each test run
  (`utils.firmware_signing_certificate()`, `utils.firmware_signature()`). The certificate is issued by a Manufacturer
  root certificate that the tests generate.
- The `checksum` of PublishFirmware and UnpublishFirmware is the MD5 of the test firmware, as 32 hexadecimal
  characters.
- The firmware `location` of UpdateFirmware is `https://example.com/firmware-v2.0.bin`, and
  `https://example.com/firmware-v1.0.bin` for the first update of TC_L_10 and TC_L_11.

## Trigger API

In every L test, the CSMS sends its requests after a Manual Action, which the trigger API performs
([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). Block L uses three `call/{Action}` endpoints, under
`/api/octt/2.0.1/{stationId}/`: the CSMS sends the station that request, with the body as its payload.

| Endpoint | Body | Called by |
|---|---|---|
| `call/UpdateFirmware` | `requestId` 1, and a `firmware` with `location`, `retrieveDateTime`, `signingCertificate` and `signature` | TC_L_01 – TC_L_11, TC_L_13 |
| `call/PublishFirmware` | `location` (`CONFIGURED_FIRMWARE_LOCATION`), `checksum` and `requestId` 1 | TC_L_17, TC_L_19, TC_L_20, TC_L_24 |
| `call/UnpublishFirmware` | `checksum` | TC_L_21, TC_L_22, TC_L_23 |

- TC_L_01 checks that the UpdateFirmwareRequest carries the `signingCertificate` and the `signature` of the body.
  TC_L_13 checks the `signingCertificate`.
- TC_L_02 asks for an `installDateTime` 5 seconds ahead, and TC_L_03 for a `retrieveDateTime` 5 seconds ahead. Each
  checks that the CSMS's request has it in the future, and waits for it.
- TC_L_06 asks for a `signature` that does not match the `signingCertificate`.
- TC_L_10 and TC_L_11 call `call/UpdateFirmware` a second time (`requestId` 2), while the first update is downloading.
- TC_L_13 calls `call/UpdateFirmware` while a transaction is ongoing.
- TC_L_17, TC_L_19, TC_L_20 and TC_L_24 check that the PublishFirmwareRequest carries `CONFIGURED_FIRMWARE_LOCATION`.

## Boots, and what the tests leave changed

- **Boot:** TC_L_01, TC_L_02, TC_L_03, TC_L_09, TC_L_10, TC_L_11 and TC_L_13 reboot to install the firmware, as their
  test cases do. After InstallRebooting the station sends a BootNotificationRequest with reason `FirmwareUpdate`, on
  the same connection, and the CSMS answers Accepted (tool validation). The station then reports the connector of
  each EVSE Available. The other L tests do not boot.
- **Nothing to restore:** no L test changes a password or a security profile, or leaves a pending boot, so
  [step 10](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) has nothing to restore after block L.
  TC_L_13 ends its transaction itself (step 9). A run that was stopped halfway can leave that transaction open: step 10
  says how to end it.
