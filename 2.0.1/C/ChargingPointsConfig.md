# Charging Points Configuration - Test Set C (Authorization)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

What the 16 tests of block C (TC_C_02 to TC_C_52) read and do. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the
setup of your CSMS, steps 3, 4 and 6 above all, and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has the same
requirements as data. Every setting has a default in `pytest.ini`, and an environment variable of the same name
overrides it.

## Station

All tests of block C use one station. Register it as in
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
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the transaction | TC_C_08, TC_C_20, TC_C_39, TC_C_40, TC_C_43, TC_C_50, TC_C_51, TC_C_52 |
| `CONFIGURED_CONNECTOR_ID` | `1` | `<Configured connectorId>`: the connector of the transaction, and of each EVSE in TC_C_47, TC_C_48 and TC_C_49 | TC_C_08, TC_C_20, TC_C_39, TC_C_40, TC_C_43, TC_C_47, TC_C_48, TC_C_49, TC_C_50, TC_C_51, TC_C_52 |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | The EVSEs of "all EVSE": TC_C_48 starts a transaction on each of the EVSEs 1 to this number | TC_C_48 |

TC_C_47 and TC_C_49 start a transaction on EVSE 1 and one on EVSE 2, as their test cases do, whatever
`CONFIGURED_NUMBER_OF_EVSES` is. If your CSMS needs the EVSEs of a station registered in advance, register both.

## ID tokens

Add these as in [step 4 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-4--add-the-id-tokens). The tests check the
`idTokenInfo` that your CSMS answers for them.

| idToken (default) | Type | Status at the CSMS | Group | Tests |
|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | `GROUP001` | TC_C_08, TC_C_39, TC_C_40, TC_C_43, TC_C_47, TC_C_48, TC_C_49 |
| `100000C39B` | Central | Accepted | `GROUP001` | TC_C_39, TC_C_40, TC_C_43, TC_C_47, TC_C_49 |
| `AABBCC02` | ISO14443 | Invalid, or unknown to the CSMS: the tests accept Invalid and Unknown | – | TC_C_02, TC_C_20 |
| `100000C06` | Central | Blocked (TC_C_06 also accepts Invalid) | – | TC_C_06 |
| `100000C07` | Central | Expired (TC_C_07 also accepts Invalid) | – | TC_C_07 |
| `MASTERC47` | Central | Accepted | The master pass group of your CSMS, for example `MASTERPASS01` | TC_C_47, TC_C_48, TC_C_49 |
| `NLTZIC00000001` | eMAID | Accepted: the configured eMAID, the CN of the contract certificate | – | TC_C_50, TC_C_51, TC_C_52 |
| `GROUP001` | Central | Accepted: the group token of the two valid idTokens | – | TC_C_39, TC_C_40, TC_C_43, as `idTokenInfo.groupIdToken` |
| `MASTERPASS01` | Central | Accepted: the group token of the master pass. An example: the group is your CSMS's choice | – | TC_C_47, TC_C_48, TC_C_49, as `idTokenInfo.groupIdToken` |

- **Groups.** TC_C_39, TC_C_40 and TC_C_43 check that your CSMS answers `idTokenInfo.groupIdToken.idToken`
  `GROUP_ID` for both valid idTokens (C09.FR.02).
- **Master pass.** The master pass group is your CSMS's choice, and only the master pass is in it: idTokens of the
  master pass group may not start a transaction (C16.FR.03), and the two valid idTokens start the transactions of
  TC_C_47, TC_C_48 and TC_C_49. Since errata 2026-09 these tests have your CSMS set its group on the station
  (`set-master-pass-group-id`), and then check that your CSMS answers that group for the master pass. They do not read
  `MASTERPASS_GROUP_ID`, which is for the OCPP 2.1 tests.
- **Without an AuthorizeRequest.** In TC_C_08 and TC_C_20 the idToken comes from the station's Authorization Cache, and
  in TC_C_40 the idTokens come from its Local Authorization List: the station sends them in a TransactionEventRequest
  only, and your CSMS checks them there (C12.FR.03). No test of the block has your CSMS send a local list.

## Settings of block C

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | `<Configured valid_idtoken_idtoken>` and its type: a valid idToken of group `GROUP_ID` | TC_C_08, TC_C_39, TC_C_40, TC_C_43, TC_C_47, TC_C_48, TC_C_49 |
| `VALID_ID_TOKEN_2`, `VALID_ID_TOKEN_TYPE_2` | `100000C39B`, `Central` | `<Configured valid_idtoken2_idtoken>` and its type: the other valid idToken of group `GROUP_ID` | TC_C_39, TC_C_40, TC_C_43, TC_C_47, TC_C_49 |
| `INVALID_ID_TOKEN`, `INVALID_ID_TOKEN_TYPE` | `AABBCC02`, `ISO14443` | `<Configured invalid_idtoken_idtoken>` and its type | TC_C_02, TC_C_20 |
| `BLOCKED_ID_TOKEN`, `BLOCKED_ID_TOKEN_TYPE` | `100000C06`, `Central` | `<Configured blocked_idtoken_idtoken>` and its type | TC_C_06 |
| `EXPIRED_ID_TOKEN`, `EXPIRED_ID_TOKEN_TYPE` | `100000C07`, `Central` | `<Configured expired_idtoken_idtoken>` and its type | TC_C_07 |
| `GROUP_ID` | `GROUP001` | `<Configured groupIdToken>`: the group of the two valid idTokens | TC_C_39, TC_C_40, TC_C_43 |
| `MASTERPASS_ID_TOKEN`, `MASTERPASS_ID_TOKEN_TYPE` | `MASTERC47`, `Central` | `<Configured masterpass_idtoken_idtoken>` and its type: the master pass | TC_C_47, TC_C_48, TC_C_49 |
| `EMAID_ID_TOKEN`, `EMAID_ID_TOKEN_TYPE` | `NLTZIC00000001`, `eMAID` | `<Configured eMAID>` and its idToken type. TC_C_51 and TC_C_52 send it where their test cases name `<Configured valid_idtoken_idtoken>`, as the specification has it (C07.FR.02) | TC_C_50, TC_C_51, TC_C_52 |

The "Configuration (tzi-OCTT settings)" block of each test's docstring lists the settings that the test reads.

## ISO 15118 contract certificates

TC_C_50, TC_C_51 and TC_C_52 authorize with the Test System's contract certificate chain in `certs/`:
`v2g_root_ca.pem`, `contract_sub_ca.pem` and the contract certificate `contract_leaf.pem`, whose CN is the eMAID. Your
CSMS trusts `certs/v2g_root_ca.pem`, knows the eMAID as valid, has no cached OCSP response for the contract certificate,
and checks the certificate with the OCSP service that the test starts on `localhost`
([step 6 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-6--set-up-iso-15118-contract-certificates-and-ocsp)).

| Test | The AuthorizeRequest carries | OCSP service | It answers |
|---|---|---|---|
| TC_C_50 | `iso15118CertificateHashData` of the contract certificate and its sub-CA, with `responderURL` `http://localhost:19080/ocsp` | Port 19080 | Good |
| TC_C_51 | The same, with `responderURL` `http://localhost:19081/ocsp` | Port 19081 | The contract certificate revoked, its sub-CA good |
| TC_C_52 | `certificate`: the contract certificate and its sub-CA, in PEM. No hash data | `http://localhost:19082/ocsp`, the OCSP URL in the certificates | Good |

The tests check that your CSMS sent OCSP requests that the service can read (RFC 6960, by POST or GET), about the
contract certificate, and about no certificate outside the chain.

## Trigger API

The tests call these endpoints, under `/api/octt/2.0.1/{stationId}/` at `CSMS_TRIGGER_ADDRESS`.
[Step 7 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api) describes them.

| Endpoint | Body | Tests |
|---|---|---|
| `call/ClearCache` | `{}` | TC_C_37 (the station answers Accepted), TC_C_38 (Rejected) |
| `set-master-pass-group-id` | None | TC_C_47, TC_C_48, TC_C_49: your CSMS sets `AuthCtrlr.MasterPassGroupId`, its master pass group, on the station |

The other tests call no endpoint.

## Boots, and what step 10 restores

- **Boots.** No test of block C boots the station: none of their test cases has a boot step.
- **Left at the CSMS.** Nothing that step 10 restores. The tests that start a transaction end it before they close,
  as every test does ([step 9](../../CSMS_SETUP.md#step-9--run-the-tests)). A run that was stopped halfway may leave
  one open in your CSMS: end it, as
  [step 10 of CSMS_SETUP.md](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) says.
