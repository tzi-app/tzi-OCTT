# Charging Points Configuration - K (Smart Charging) Test Suite

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 32 tests of block K play the Charging Station side of the OCTT smart charging test cases against your CSMS: set,
get and clear charging profiles (K01, K09, K10), composite schedules (K08), a remote start with a charging profile
(K05), external charging limits (K12, K13) and ISO 15118 charging schedules (K15, K16, K17). This page lists what they
read and do. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup step by step, and
[docs/csms_setup.yaml](../../docs/csms_setup.yaml) has its requirements as data. Each test's docstring lists its
settings, and its `.mermaid` file shows its messages.

## Station

Every block K test connects as `CP201_SP1`, with security profile 1 (Basic Auth). Register it as
[step 3](../../CSMS_SETUP.md#step-3--register-the-charging-stations) describes.

| Setting | Default | What it is |
|---|---|---|
| `CP201_SP1` | `CP201_SP1` | The station's identity, also its Basic Auth user name |
| `BASIC_AUTH_CP_PASSWORD` | `test1234test1234` | The station's Basic Auth password |
| `CSMS_ADDRESS` | `wss://localhost:9000` | The address of the CSMS |
| `CSMS_ADDRESS_SP1` | empty: `CSMS_ADDRESS` | The address of the CSMS for security profile 1, for a CSMS that serves it at an address of its own |
| `TLS_CA_CERT` | `certs/ca.pem` | The CA certificate that the CSMS's server certificate is verified against, at a `wss://` address |

- The station connects at `<address>/CP201_SP1`, with the subprotocol `ocpp2.0.1`.
- At a `wss://` address it uses TLS, without a client certificate. Security profile 1 has no TLS in OCPP, so
  `CSMS_ADDRESS_SP1` may also be a `ws://` address.
- No block K test uses the other stations, `CSMS_ADDRESS_SP2`, `CSMS_ADDRESS_SP3` or a client certificate.

## EVSE and connector

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>` | All except TC_K_03, TC_K_05, TC_K_10, TC_K_31, TC_K_43, TC_K_44, TC_K_48, TC_K_50 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`, the connector of the transaction | TC_K_29, TC_K_37, TC_K_51, TC_K_53, TC_K_55, TC_K_57–TC_K_60, TC_K_70 |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The EVSEs of the station, 1 to this number: TC_K_31 reports a charging profile for each | TC_K_31 |
| `CONFIGURED_NUMBER_PHASES` | `3` | `<Configured numberPhases>`, of the charging profiles that the CSMS is asked for. TC_K_01–TC_K_03, TC_K_10 and TC_K_15 check it (omitted is also right where it is 3) | TC_K_01–TC_K_04, TC_K_10, TC_K_15, TC_K_19, TC_K_37, TC_K_58–TC_K_60, TC_K_70 |

The test cases also use EVSE 0, the station as a whole (TC_K_03, TC_K_05, TC_K_10, TC_K_29, TC_K_44, TC_K_70), and
TC_K_43 uses EVSE 1 whatever `CONFIGURED_EVSE_ID` is.

## ID tokens

Add the token as [step 4](../../CSMS_SETUP.md#step-4--add-the-id-tokens) describes.

| Token | Type | Status at your CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | TC_K_29, TC_K_51, TC_K_53, TC_K_55, TC_K_57–TC_K_60, TC_K_70 (reusable state Authorized); TC_K_37 |

- In the reusable state Authorized, the station sends an AuthorizeRequest and a TransactionEventRequest with the token,
  and checks that your CSMS answers both with `idTokenInfo.status` Accepted.
- TC_K_37 has your CSMS start a transaction with the token (RequestStartTransactionRequest).

## Smart charging settings

The values of the charging profiles: those that the tests ask your CSMS to send and then check in its requests, and
those of the profiles that the station reports. Your CSMS does not need them configured: the trigger API calls carry
them.

| Setting | Default | What it is | Tests that read it |
|---|---|---|---|
| `CONFIGURED_CHARGING_PROFILE_ID` | `1` | `<Configured chargingProfileId>`: the id of the charging profiles that the CSMS is asked for, and of those that the station reports | TC_K_01–TC_K_04, TC_K_10, TC_K_15, TC_K_19, TC_K_29–TC_K_37, TC_K_60, TC_K_70 |
| `CONFIGURED_STACK_LEVEL` | `0` | `<Configured stackLevel>` | TC_K_01–TC_K_06, TC_K_08, TC_K_10, TC_K_15, TC_K_19, TC_K_29–TC_K_37, TC_K_52, TC_K_60, TC_K_70 |
| `CONFIGURED_CHARGING_PROFILE_PURPOSE` | `TxDefaultProfile` | `<Configured chargingProfilePurpose>`: the purpose in the GetChargingProfilesRequests, and of the profiles that the station reports | TC_K_29–TC_K_36 |
| `CONFIGURED_CHARGING_RATE_UNIT` | `A` | `<Configured chargingRateUnit>`, `A` or `W`. Of a limit "6.0 or 6000.0", the first is in A, the second in W | TC_K_01–TC_K_05, TC_K_10, TC_K_15, TC_K_19, TC_K_29–TC_K_37, TC_K_43, TC_K_44, TC_K_52, TC_K_58–TC_K_60, TC_K_70 |
| `CONFIGURED_CHARGING_SCHEDULE_DURATION` | `300` | `<Configured duration>` and `<Configured Charging Schedule Duration>`, in seconds | TC_K_01, TC_K_03, TC_K_04, TC_K_10, TC_K_15, TC_K_19, TC_K_43, TC_K_44, TC_K_70 |
| `CONFIGURED_RECURRENCY_KIND` | `Daily` | `<Configured recurrencyKind>` | TC_K_19 |
| `CONFIGURED_CHARGING_LIMIT_SOURCE` | `CSO` | `<Configured chargingLimitSource>` | TC_K_34 |

## Trigger API

The tests make your CSMS send its requests through the trigger API of
[step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api). Block K uses one endpoint of it, `call/{Action}`:
`POST /api/octt/2.0.1/{stationId}/call/{Action}`, with the OCPP request payload as its body. The test then checks the
request that your CSMS sends.

| Endpoint | Your CSMS sends | Tests |
|---|---|---|
| `call/SetChargingProfile` | A SetChargingProfileRequest | TC_K_01–TC_K_04, TC_K_10, TC_K_15, TC_K_19, TC_K_58–TC_K_60, TC_K_70. TC_K_04 and TC_K_70 call it twice |
| `call/ClearChargingProfile` | A ClearChargingProfileRequest | TC_K_05, TC_K_06, TC_K_08 |
| `call/GetChargingProfiles` | A GetChargingProfilesRequest | TC_K_05 (Memory State), TC_K_29–TC_K_36, TC_K_52 |
| `call/GetCompositeSchedule` | A GetCompositeScheduleRequest | TC_K_43, TC_K_44 |
| `call/RequestStartTransaction` | A RequestStartTransactionRequest with a charging profile | TC_K_37 |

Six tests call no endpoint:

- TC_K_48, TC_K_50 and TC_K_51: the station sends a NotifyChargingLimitRequest or a ClearedChargingLimitRequest, and
  your CSMS answers.
- TC_K_53, TC_K_55 and TC_K_57: after a NotifyEVChargingNeedsRequest, your CSMS sends a TxProfile for the transaction by
  itself (K15.FR.07, K17.FR.07). So it does in the reusable state ISO15118SmartCharging, of TC_K_53 and
  TC_K_57–TC_K_59. Where the test case allows the status Processing (all but TC_K_55), the station then waits at least
  60 seconds for it.
- In TC_K_55 your CSMS rejects an EV charging schedule beyond its limits and renegotiates with a new TxProfile
  (K15.FR.12, K15.FR.13). In TC_K_53 it sends no other SetChargingProfileRequest without cause.

## Boots and changes at your CSMS

- No block K test boots the station: none of their test cases has a boot step.
- No block K test leaves a change at your CSMS that
  [step 10](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) restores: no password, security profile or
  pending boot. The tests with a transaction (TC_K_29, TC_K_37, TC_K_51, TC_K_53, TC_K_55, TC_K_57–TC_K_60, TC_K_70)
  end it at the end of the test ([step 9](../../CSMS_SETUP.md#step-9--run-the-tests)). A run that was stopped halfway
  may leave one open.
