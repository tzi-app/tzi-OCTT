# Setting up your CSMS for tzi-OCTT

tzi-OCTT plays the Charging Station side of the OCA OCTT test cases against your CSMS: 252 OCPP 2.0.1 test files
(blocks A–P) and 75 OCPP 1.6J test files. This guide takes you from a fresh checkout to a test run against your own
CSMS.

You will:

1. [Install tzi-OCTT](#step-1--install-tzi-octt)
2. [Set up TLS on your CSMS](#step-2--set-up-tls-on-your-csms)
3. [Register the six test charging stations](#step-3--register-the-charging-stations)
4. [Add the ID tokens](#step-4--add-the-id-tokens)
5. [Configure a tariff](#step-5--configure-a-tariff-block-i)
6. [Set up ISO 15118 contract certificates and OCSP](#step-6--set-up-iso-15118-contract-certificates-and-ocsp)
7. [Implement the trigger API](#step-7--implement-the-trigger-api), which most tests depend on
8. [Point tzi-OCTT at your CSMS](#step-8--point-tzi-octt-at-your-csms)
9. [Run the tests](#step-9--run-the-tests)
10. [Reset the stations before a rerun](#step-10--reset-the-stations-before-a-rerun)

Steps 2–7 are changes in your CSMS. Their default values are in `pytest.ini`; if your CSMS needs different values, change
them in step 8.

Each step ends with a check: a command, and what it prints when the step is done. The checks of steps 3–7 run tests,
so if your CSMS is not at the default addresses, set them first (step 8).
[docs/csms_setup.yaml](docs/csms_setup.yaml) has the requirements of these steps as data, and
[docs/trigger_api.openapi.yaml](docs/trigger_api.openapi.yaml) the trigger API of step 7 as an OpenAPI document.
A script that provisions your CSMS can take the stations, ID tokens and tariff from [csms_setup.py](csms_setup.py),
which reads the YAML file with your settings applied: `python csms_setup.py json` prints them.

---

## Step 1 — Install tzi-OCTT

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Run pytest from the repository root, because the certificate paths in `pytest.ini` are relative to it.

**Check:**

```bash
.venv/bin/pytest --collect-only -q ./2.0.1 | tail -1
```

It prints `254 tests collected` and the time it took: TC_A_04 and TC_A_06 count twice. `./1.6` collects 76, with
TC_085 twice.

## Step 2 — Set up TLS on your CSMS

Security profiles 2 and 3 connect over TLS. Profile 1 has no TLS in OCPP (Part 2, A, Table 13), so a station uses TLS
for it only at a `wss://` address; by default every profile has the same `wss://` address (step 8). Your CSMS needs a
secure WebSocket endpoint; the default is `wss://localhost:9000` (`CSMS_ADDRESS`). The certificates are in `certs/`. To make new ones, run
`./generate_certs.sh`, which regenerates all of them.

1. **Server certificates.** Serve **both** of these. Each is for `localhost` and is issued by `certs/ca.pem`:
   - `certs/server.pem` + `certs/server.key` (ECDSA)
   - `certs/server_rsa.pem` + `certs/server_rsa.key` (RSA)

   TC_A_04 and TC_A_07 (and 1.6 TC_086 and TC_087) check all four TLS 1.2 cipher suites of A00.FR.318. Two of them need
   an EC certificate and two an RSA certificate. Serve both certificates at the same address, or serve the RSA one at
   an address of its own for security profiles 2 and 3 and set `CSMS_ADDRESS_SP2_RSA` and `CSMS_ADDRESS_SP3_RSA`
   (step 8). The tests verify the server certificate against `TLS_CA_CERT` (`certs/ca.pem`) and check that its
   CN is the host name. If you use your own certificates, point `TLS_CA_CERT` at their root.
2. **Client certificates (security profile 3).** Trust `certs/ca.pem` as the issuer of client certificates.
   - The test station presents `certs/client.pem`, with **CN=CP_1**: CP_1 is the stations' serial number. The
     Charging Station certificates that the tests have your CSMS sign carry it as their CN too (A00.FR.511). If your
     CSMS checks the CN against the station's serial number (A00.FR.405, B01.FR.12), give the security profile 3
     stations serial number CP_1.
   - The CSMS must refuse `certs/invalid_client.pem`, which is self-signed (TC_A_08).
   - In TC_A_13 the station reconnects with the combined certificate that your CSMS signed for it (A02.FR.08). That
     certificate leads to the configured V2G certificate chain (step 6), so accept client certificates of that chain
     too: trust its root, `certs/v2g_root_ca.pem` by default (`CONFIGURED_V2G_ROOT_CERT`).
3. **TLS versions.** Accept TLS 1.2 and higher only, and terminate a handshake with a lower version (TC_A_06).

**Check:** the two server certificates, verified as the tests do, against `certs/ca.pem` and the host name. Give the
host and port of `CSMS_ADDRESS`:

```bash
.venv/bin/python - localhost 9000 <<'EOF'
import socket, ssl, sys
host, port = sys.argv[1], int(sys.argv[2])
for cipher in ('ECDHE-ECDSA-AES128-GCM-SHA256', 'AES128-GCM-SHA256'):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations('certs/ca.pem')
    ctx.load_cert_chain('certs/client.pem', 'certs/client.key')
    ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    ctx.set_ciphers(cipher)
    try:
        with ctx.wrap_socket(socket.create_connection((host, port)), server_hostname=host) as tls:
            print(tls.version(), tls.cipher()[0])
    except OSError as error:
        print(cipher, 'failed:', error)
EOF
```

It prints:

```text
TLSv1.2 ECDHE-ECDSA-AES128-GCM-SHA256
TLSv1.2 AES128-GCM-SHA256
```

The first line needs the EC certificate, the second the RSA one. If the RSA certificate has an address of its own, the
second line fails here, and passes at that address. The check of step 3 covers client certificates and TLS versions.

## Step 3 — Register the charging stations

Register these six stations in your CSMS. The login of a Basic Auth station is its station ID with the password
`test1234test1234` (`BASIC_AUTH_CP_PASSWORD`). A password of your own needs at least 16 characters (A00.FR.205).

| Station ID | Set by variable | OCPP | Security profile | Authenticates with | Used by |
|---|---|---|---|---|---|
| `CP201_SP1` | `CP201_SP1` | 2.0.1 | 1: Basic Auth | `CP201_SP1` / `test1234test1234` | All 2.0.1 blocks (A–P) |
| `CP202_SP2` | `CP201_SP2` | 2.0.1 | 2: TLS + Basic Auth | `CP202_SP2` / `test1234test1234` | Block A |
| `CP202_SP3` | `CP201_SP3` | 2.0.1 | 3: TLS client certificate | `certs/client.pem` | Block A |
| `CP16_SP1` | `CP16_SP1` | 1.6 | 1: Basic Auth | `CP16_SP1` / `test1234test1234` | Most 1.6 tests |
| `CP16_SP2` | `CP16_SP2` | 1.6 | 2: TLS + Basic Auth | `CP16_SP2` / `test1234test1234` | 1.6 TC_083, which upgrades it to profile 3 |
| `CP16_SP3` | `CP16_SP3` | 1.6 | 3: TLS client certificate | `certs/client.pem` | 1.6 TLS / certificate tests |

- **Register the values, not the variable names.** `CP201_SP2` and `CP201_SP3` are variables whose default values are
  `CP202_SP2` and `CP202_SP3`.
- **Accept each station only with its own security profile.** Block A checks that other profiles are refused.
- **The simulated station has one EVSE with one connector:** EVSE 1, connector 1, connector type `cType2`
  (`CONFIGURED_EVSE_ID`, `CONFIGURED_CONNECTOR_ID`, `CONFIGURED_CONNECTOR_TYPE`). TC_C_47 and TC_C_49 also use EVSE 2,
  as their test cases do. If your CSMS needs EVSEs registered in advance, register both.

**Check:** the tests of logins, TLS handshakes and a boot, none of which needs the trigger API:

```bash
.venv/bin/pytest -q -p no:warnings ./2.0.1/A/test_tc_a_0{1,2,3,4,6,7,8}_csms.py ./2.0.1/B/test_tc_b_01_csms.py
.venv/bin/pytest -q -p no:warnings ./1.6/test_tc_0{01,85,86,87,88}_csms.py
```

They print `10 passed`, then `6 passed`. TC_A_04 and TC_A_06 run once for security profile 2 and once for 3, and
1.6 TC_085 gives two results.

## Step 4 — Add the ID tokens

| Token | Type | Status in your CSMS | Group | Set by variables | Used by |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | B–L, N; 1.6 |
| `100000C01` | Central | Accepted | GROUP001 | `VALID_IDTOKEN_IDTOKEN`, `VALID_IDTOKEN_TYPE` | O |
| `100000C39B` | Central | Accepted | GROUP001 | `VALID_ID_TOKEN_2`, `VALID_ID_TOKEN_TYPE_2` | C, D |
| `AABBCC02` | ISO14443 | Invalid (or unknown) | – | `INVALID_ID_TOKEN`, `INVALID_ID_TOKEN_TYPE` | C, E; 1.6 |
| `100000C06` | Central | Blocked | – | `BLOCKED_ID_TOKEN`, `BLOCKED_ID_TOKEN_TYPE` | C; 1.6 |
| `100000C07` | Central | Expired | – | `EXPIRED_ID_TOKEN`, `EXPIRED_ID_TOKEN_TYPE` | C; 1.6 |
| `MASTERC47` | Central | Accepted (master pass) | MASTERPASS01 | `MASTERPASS_ID_TOKEN`, `MASTERPASS_ID_TOKEN_TYPE` | C |
| `GROUP001` | Central | Accepted (the group token) | – | `GROUP_ID` | C, H |
| `MASTERPASS01` | Central | Accepted (the group token of the master pass) | – | – | C |
| `NLTZIC00000001` | eMAID | Accepted (contract; step 6) | – | `EMAID_ID_TOKEN`, `EMAID_ID_TOKEN_TYPE` | C (TC_C_50–52) |

- **ISO14443 tokens are card UIDs**: 4 or 7 bytes in hexadecimal, so 8 or 14 characters (Part 2, IdTokenEnumType).
  If you use tokens of your own, keep to that.
- **The master pass has a group of its own.** `MASTERPASS01` is an example: the master pass group is your CSMS's
  choice. Only `MASTERC47` is in it, because the tokens of the master pass group may not start a transaction
  (C16.FR.03). TC_C_47–49 have your CSMS set this group on the station as `AuthCtrlr.MasterPassGroupId`
  (`set-master-pass-group-id`, step 7). They then check that your CSMS answers this group for `MASTERC47`.
- **The eMAID is an ISO 15118 eMAID** (Part 2, IdTokenEnumType): country code, provider ID, `C`, an 8-character
  instance and an optional check digit, so 14 or 15 characters. It is also the CN of the contract certificate: to use
  another one, regenerate the chain with `CONTRACT_EMAID=<eMAID> ./generate_contract_certs.sh`.
- **Some 1.6 tests create** Blocked and Expired tokens at run time through `create-token` (step 7).

**Check:** tests that authorize these tokens:

```bash
.venv/bin/pytest -q -p no:warnings ./2.0.1/C/test_tc_c_{02,06,07,39,47}_csms.py
.venv/bin/pytest -q -p no:warnings ./1.6/test_tc_0{03,23_1}_csms.py
```

They print `5 passed`, then `2 passed`. They cover every token except `100000C01` (block O uses it with the trigger
API), the eMAID (step 6), and the two that 1.6 tests create (step 7). TC_C_47 also needs the trigger API: its Manual
Action is `set-master-pass-group-id` (step 7).

## Step 5 — Configure a tariff (block I)

Give `CP201_SP1` an energy-based tariff (a price per kWh), so that your CSMS can tell the cost of its transactions.
[docs/csms_setup.yaml](docs/csms_setup.yaml) has €0.25 per kWh and nothing else; the tests check that your CSMS
reports a cost, not the amount:

- **TC_I_01:** after every periodic meter value, the CSMS reports the running cost, either as `totalCost` in the
  TransactionEventResponse or with a CostUpdatedRequest. The test's transaction carries no `Transaction.Begin` meter
  value, so its first periodic reading is also its first reading.
- **TC_I_02:** the final TransactionEventResponse includes `totalCost`.

**Check:**

```bash
.venv/bin/pytest -q -p no:warnings ./2.0.1/I
```

It prints `2 passed`.

## Step 6 — Set up ISO 15118 contract certificates and OCSP

TC_C_50, TC_C_51, TC_C_52 and TC_M_24 use the Test System's (V2G) certificate chain in `certs/`. All its keys are ECDSA:

```text
v2g_root_ca.pem  ->  contract_sub_ca.pem  ->  contract_leaf.pem  (CN = NLTZIC00000001)
```

1. **Trust `certs/v2g_root_ca.pem`** in your CSMS as the V2G / MO root for contract certificates. For tzi-csms, set
   `CONTRACT_CERTIFICATE_TRUSTED_CA_PEM_PATH`.
   - Without it, a CSMS that verifies the chain (C07.FR.05) answers `CertChainError` (C07.FR.17).
   - TC_M_24 does not need it: the CSMS passes the OCSP response on to the station.
2. **Know `NLTZIC00000001` as a valid eMAID** (step 4). The contract certificate's CN equals it.
3. **Let your CSMS reach the services the tests start on `localhost`.** They speak plain HTTP:

   | Service | Port | Tests | What your CSMS does with it |
   |---|---|---|---|
   | Mock OCSP responder (`mock_ocsp_responder.py`) | 19080 | TC_C_50, TC_M_24 | Sends RFC 6960 OCSP requests to the `responderURL` it was given, by POST or GET |
   | | 19081 | TC_C_51 | |
   | | 19082 | TC_C_52 | Same, at the URL the certificates name in their AIA extension (`http://localhost:19082/ocsp`) |
   | Mock CPS proxy (`mock_cps_proxy.py`) | 19081 | TC_M_26, TC_M_28; 2.1: TC_M_100 | Forwards Get15118EVCertificate: POST JSON `{stationId, chargePointId, request: {action, iso15118SchemaVersion, exiRequest}}`, answer `{status, exiResponse}`. For ISO 15118-20 the request also has `maximumContractCertificateChains` and `prioritizedEMAIDs`, the answer `remainingContracts` |

   - The OCSP responder answers like a CA's responder: about each requested certificate, signed by the CA that issued
     it. A sub-CA answer carries the sub-CA certificate.
   - It takes a request by POST or by GET (RFC 6960, Appendix A), with one CertID or several. It refuses a request
     about certificates of more than one issuer (`unauthorized`): one response has one signer, and a CA answers only
     for the certificates it issued. Ask about such certificates in a request each.
   - The CPS proxy interface is the one tzi-csms uses (`CPS_PROXY_URL`). If your CSMS reaches its certificate
     provisioning service differently, TC_M_26 and TC_M_28 need an adapter.
4. **The EV's requests in TC_M_26, TC_M_28 and TC_M_100 (2.1) are real ISO 15118 messages**, EXI encoded and
   signed, as OCPP defines exiRequest ("Raw CertificateInstallationReq request from EV, Base64 encoded"):
   - TC_M_26: the ISO 15118-2 CertificateInstallationReq carries the EV's OEM provisioning certificate,
     `certs/oem_provisioning.pem` (`oem_root_ca.pem` -> `oem_sub_ca.pem` -> `oem_provisioning.pem`, ECDSA P-256),
     and is signed with its key;
   - TC_M_28: the ISO 15118-2 CertificateUpdateReq carries the contract certificate chain above and its eMAID, and
     is signed with the contract key;
   - TC_M_100: the ISO 15118-20 CertificateInstallationReq carries the EV's ISO 15118-20 OEM provisioning certificate
     chain, `certs/oem_provisioning_20.pem` and `oem_sub_ca_20.pem` (under `oem_root_ca_20.pem`, ECDSA secp521r1),
     and is signed with its key. It asks for 10 contract certificate chains, with `CONFIGURED_PRIORITIZED_EMAIDS`
     first, as the test's own fields do.

   The ISO 15118-2 requests name `v2g_root_ca.pem` as the root certificate that the EV trusts. ISO 15118-20 has V2G
   roots of its own, so the ISO 15118-20 request names `v2g_root_ca_20.pem` (ECDSA secp521r1). Your CSMS passes the
   requests on to its certificate provisioning service as they are. A provisioning service that checks them has to
   trust `oem_root_ca.pem` and `oem_root_ca_20.pem`, and know `v2g_root_ca.pem` and `v2g_root_ca_20.pem`.

   The requests are samples, in `certs/ev_certificate_requests.json`, made once from those certificates. To send your
   own, replace them there, with the fingerprints of the certificates they carry or name.
5. **To regenerate the chain**, run `./generate_contract_certs.sh`. `CONTRACT_EMAID` sets the CN and
   `CONTRACT_OCSP_URL` sets the AIA URL. The sample requests keep the certificates they were made from: after a new
   chain, TC_M_26 and TC_M_28 send them as they are and warn that they carry or name the earlier certificates, and so
   does TC_M_100 with another `CONFIGURED_PRIORITIZED_EMAIDS`. The OEM certificates and `v2g_root_ca_20.pem` are
   sample files that no script here regenerates.
6. **TC_A_12, TC_A_13 and TC_A_112 (2.1) check the chain of the V2G certificate that your CSMS has signed for the
   station** (in TC_A_13 the combined certificate, whose SignCertificateRequest has no certificateType): it has to lead
   to "the configured V2G certificate chain", by default `v2g_root_ca.pem` and `contract_sub_ca.pem`. In TC_A_13 the
   station then reconnects with that certificate (step 2).
   If your CSMS has its V2G certificates signed by another PKI, set `CONFIGURED_V2G_ROOT_CERT` to that PKI's root
   certificate, and `CONFIGURED_V2G_SUB_CA_CERTS` to its sub-CA certificates that your CSMS does not send in the
   chain (comma separated; empty when it sends them all).
   TC_A_112 (2.1) asks for a V2G certificate of ISO 15118-20 (V2G20Certificate). If your CSMS signs those with a
   chain of their own, set `CONFIGURED_V2G20_ROOT_CERT` and `CONFIGURED_V2G20_SUB_CA_CERTS` to it in the same way;
   without them, TC_A_112 checks the chain above.

**Check:**

```bash
.venv/bin/pytest -q -p no:warnings ./2.0.1/C/test_tc_c_5{0,1,2}_csms.py ./2.0.1/M/test_tc_m_24_csms.py
```

It prints `4 passed`.

## Step 7 — Implement the trigger API

**OCTT test cases are interactive.** Many of them test a request that the CSMS sends on its own initiative, such as a
reset, a remote start or a reservation. A CSMS sends such a request only when someone asks it to, so the official test
case documents mark that moment as a **Manual Action**: a person has to make the CSMS send the request before the
scenario can go on.

For example, TC_B_20 (Reset Charging Station - Without ongoing transaction):

1. **Manual Action:** "Request the CSMS to reboot the Charging Station with type OnIdle".
2. The CSMS sends a ResetRequest, and the test station answers Accepted.
3. The test station reboots: it sends a BootNotification and the status of its connectors.

Step 2 can only happen after someone has done step 1. To keep a human out of the loop, tzi-OCTT does step 1 over HTTP.
The test sends:

```http
POST http://localhost:5001/api/octt/2.0.1/CP201_SP1/call/Reset
Content-Type: application/json

{"type": "OnIdle"}
```

Your CSMS then sends the ResetRequest, as if a person had asked for the reboot. **So your CSMS has to provide these
endpoints.** 179 of the 252 2.0.1 test files and 58 of the 75 1.6 test files use them. Without the API, nothing starts
the CSMS side of those exchanges, and the tests fail.

**Conventions:**
- Every endpoint is a `POST` with a JSON body (`Content-Type: application/json`) under `CSMS_TRIGGER_ADDRESS`, whose
  default is `http://localhost:5001`.
- Answer with HTTP 200 and a JSON body. The client parses the body as JSON, but no test inspects it. tzi-csms returns
  the station's response payload.
- The client waits up to 30 seconds. The station is connected to your CSMS when a test calls an endpoint that sends
  it a request.
- Request bodies use the OCPP message's own camelCase field names unless noted otherwise.
- Answer once the station has answered the request, whatever it answered. If your CSMS cannot do what an endpoint
  asks, answer with an error status (4xx or 5xx) and the reason: the test then fails at once, instead of waiting for a
  request that does not come.

[docs/trigger_api.openapi.yaml](docs/trigger_api.openapi.yaml) has these endpoints as an OpenAPI 3.1 document, with
a JSON schema for each request body, and the experimental OCPP 2.1 endpoints as well.

### OCPP 2.0.1: `/api/octt/2.0.1/{stationId}/…`

| Endpoint | Body | What your CSMS does |
|---|---|---|
| `call/{Action}` | The OCPP request payload | Sends a CALL with that action and payload to the station. 165 of the 252 test files use it, for the 36 actions listed below |
| `trigger-message` | TriggerMessageRequest payload | Sends TriggerMessage |
| `update-basic-auth-password` | none | Generates a new Basic Auth password and sets it on the station (SetVariables `SecurityCtrlr.BasicAuthPassword`, A01) |
| `get-variables` | `{"getVariableData": [...]}` | Sends GetVariablesRequest(s), split by the station's ItemsPerMessageGetVariables (B06.FR.05). TC_B_08 first has your CSMS read that limit through `get-variables` |
| `set-variables` | `{"setVariableData": [...]}` | Sends SetVariablesRequest(s), split by the station's ItemsPerMessageSetVariables (B05.FR.11) |
| `clear-variable-monitoring` | `{"id": [...]}` | Clears these monitors: sends ClearVariableMonitoringRequest(s), split by the station's ItemsPerMessageClearVariableMonitoring (N06.FR.04). Answer once the station has answered them all. TC_N_18 first has your CSMS read that limit through `get-variables`, as TC_N_01, TC_N_02, TC_N_03 and TC_N_60 do in their memory state |
| `set-master-pass-group-id` | none | Sets your CSMS's master pass group (step 4) on the station: a SetVariablesRequest for `AuthCtrlr.MasterPassGroupId`. TC_C_47, TC_C_48 and TC_C_49: since errata 2026-09, the CSMS provides the MasterPassGroupId |
| `set-pending-boot` | `{"pending": true}` or `false` | The station's BootNotifications, from the next one on, are answered Pending (`true`) or Accepted (`false`), until it is called again. No OCPP message |
| `set-security-profile` | `{"security_profile": n}` | Records that the station now uses that profile, as after a completed upgrade, and refuses lower profiles from it. No OCPP message. No 2.0.1 test calls it: after the upgrade of TC_A_19 (SetNetworkProfile, NetworkConfigurationPriority, Reset), your CSMS refuses lower profiles by itself (A05.FR.07). The 2.1 tests use it |
| `delete-certificate` | `{"certificateType": "CSMSRootCertificate"}`, a GetCertificateIdUseEnumType value | Deletes the station's installed certificate of that type: sends a GetInstalledCertificateIdsRequest for the type, then a DeleteCertificateRequest with the certificateHashData that the station reported for it, with the same hashAlgorithm (M04.FR.07). Answer once the station has answered the DeleteCertificateRequest, and with an error status when it reports no certificate of the type. TC_M_20 and TC_M_21 |

The actions sent through `call/{Action}`:

> CancelReservation, ChangeAvailability, ClearCache, ClearChargingProfile, ClearDisplayMessage,
> ClearVariableMonitoring, CustomerInformation, DeleteCertificate, GetBaseReport, GetChargingProfiles,
> GetCompositeSchedule, GetDisplayMessages, GetInstalledCertificateIds, GetLocalListVersion, GetLog,
> GetMonitoringReport, GetReport, GetTransactionStatus, InstallCertificate, PublishFirmware,
> RequestStartTransaction, RequestStopTransaction, ReserveNow, Reset, SendLocalList, SetChargingProfile,
> SetDisplayMessage, SetMonitoringBase, SetMonitoringLevel, SetNetworkProfile, SetVariableMonitoring, SetVariables,
> TriggerMessage, UnlockConnector, UnpublishFirmware, UpdateFirmware

### OCPP 1.6: `/api/octt/1.6/{stationId}/{action}`

The body is the OCPP 1.6 request payload, and your CSMS sends the matching CALL to the station. The actions are in
kebab-case:

> cancel-reservation, certificate-signed, change-availability, change-configuration, clear-cache,
> clear-charging-profile, delete-certificate, extended-trigger-message, get-composite-schedule, get-configuration,
> get-diagnostics, get-installed-certificate-ids, get-local-list-version, get-log, install-certificate,
> remote-start-transaction, remote-stop-transaction, reserve-now, reset, send-local-list, set-charging-profile,
> signed-update-firmware, trigger-message, unlock-connector, update-firmware

### Shared

| Endpoint | Body | What your CSMS does |
|---|---|---|
| `/api/octt/set-basic-auth-password` | `{"station_id": "...", "password": "..."}` | Stores a new Basic Auth password for the station. No OCPP message |
| `/api/octt/create-token` | `{"token_id": "...", "status": "Blocked"}` or `"Expired"` | Creates or updates an ID token with that status |

The reference implementation is tzi-csms (`src/octt/`, built with `--features octt-triggers`).

**Check:** first that the API answers, then a whole Manual Action in each suite:

```bash
curl -s -w ' %{http_code}\n' -X POST -H 'Content-Type: application/json' -d '{"pending": false}' \
  http://localhost:5001/api/octt/2.0.1/CP201_SP1/set-pending-boot
.venv/bin/pytest -q -p no:warnings ./2.0.1/B/test_tc_b_20_csms.py
.venv/bin/pytest -q -p no:warnings ./1.6/test_tc_0{13,23_2,23_3}_csms.py
```

The first prints your CSMS's JSON answer and then `200`, for example `{"status": "Accepted"} 200`. The tests print
`1 passed`, then `3 passed`. `set-pending-boot` with `false` sends no OCPP message: the station's next boot is
accepted, as it would be anyway. TC_B_20 (2.0.1) and TC_013 (1.6) reset the station through the API, and TC_023_2 and
TC_023_3 create their tokens with `create-token`.

## Step 8 — Point tzi-OCTT at your CSMS

`pytest.ini` holds every setting as a default (`D:`). A default is only used when the environment variable of the same
name is not set, so you can override any setting from your shell:

```bash
export CSMS_ADDRESS=wss://csms.example.test:9000        # your CSMS's WebSocket endpoint
export CSMS_TRIGGER_ADDRESS=http://csms.example.test:5001
export CP201_SP1=MY_TEST_STATION                         # if you registered other station IDs
```

If your CSMS serves the security profiles at different addresses, a port each for example, set
`CSMS_ADDRESS_SP1`, `CSMS_ADDRESS_SP2` and `CSMS_ADDRESS_SP3`; one that is not set is `CSMS_ADDRESS`. A station
connects at the address of the security profile it connects with: the one it is registered with (step 3), or
the new one in a test that upgrades it (TC_A_19, 1.6 TC_083). The network profiles that these tests have your
CSMS send carry that address as well. Security profile 1 has no TLS in OCPP, so its address can be a `ws://` one,
where the stations connect without TLS.

If your CSMS serves its RSA server certificate (step 2) at an address of its own, set `CSMS_ADDRESS_SP2_RSA` and
`CSMS_ADDRESS_SP3_RSA` to it, for security profile 2 and 3; one that is not set is the address of the profile. Only
the TLS handshakes with the two TLS_RSA cipher suites connect there (TC_A_04, TC_A_07, 1.6 TC_086 and TC_087).
Every other connection, and the handshakes with the two ECDHE_ECDSA suites, use the address of the profile.

If the CSMS does not run on `localhost`, it still has to reach the mock services of step 6 on this machine's
`localhost` ports 19080–19082. Its server certificate must also match the host name in `CSMS_ADDRESS`. All settings are
listed in the [reference](#reference-all-settings).

**Check:** in the shell where you set these variables, the checks of steps 3–7 print what they should.

## Step 9 — Run the tests

```bash
.venv/bin/pytest -v -p no:warnings ./2.0.1/A/test_tc_a_01_csms.py   # one test
.venv/bin/pytest -v -p no:warnings ./2.0.1/A                        # one block
.venv/bin/pytest -v -p no:warnings ./2.0.1                          # all of 2.0.1
.venv/bin/pytest -v -p no:warnings ./1.6                            # all of 1.6
```

- **Run the two suites in separate sessions.** They have modules with the same names (`trigger.py`, `conftest.py`), so a
  single session with both fails to import.

- **For a first run, go one test file at a time**, block by block, and fix each failure before moving on. Most early
  failures are setup problems; see [troubleshooting](#troubleshooting).
- **`--log-messages` prints every OCPP message** the test sends and receives. [DEBUGGING.md](DEBUGGING.md) shows how
  to read it, and how to use it without a terminal, for example in CI.
- **Every test ends the transactions it leaves running.** Many scenarios end while a transaction runs (TC_003 ends
  while charging). After the last step, the station ends each transaction it still has, as when the driver
  unplugs: a StopTransaction with reason `EVDisconnected` (1.6), or a TransactionEvent `Ended` with triggerReason
  `EVCommunicationLost` and stoppedReason `EVDisconnected` (2.0.1, 2.1). It then answers your CSMS until it has
  been quiet for `CSMS_CLOSE_QUIET` seconds. The next test so starts without an open transaction, also when your
  CSMS allows an idToken in one transaction at a time (ConcurrentTx). In the `--log-messages` trace these messages
  are marked `(end of test)`.
- **A 2.0.1 test also frees its connectors.** The 2.0.1 tests do not boot the station unless their test case does. So
  after ending the transactions, the station reports each connector that it last reported in another status than
  Available (Occupied, Reserved, Unavailable, Faulted) as Available: a StatusNotification and a NotifyEvent of its
  AvailabilityState. These messages are marked `(end of test)` as well.

**Check:** a run of a whole suite ends with `254 passed` for `./2.0.1`, and `76 passed` for `./1.6`. Each failure is a
finding about your CSMS or its setup.

## Step 10 — Reset the stations before a rerun

Some tests change a station's configuration in your CSMS: its Basic Auth password (TC_A_09, TC_A_10, 1.6 TC_073) or its
security profile (TC_A_19, which leaves `CP202_SP2` at profile 3, or `CP201_SP1` at profile 2 when
`CONFIGURED_SECURITY_PROFILE` is 1; 1.6 TC_083, which leaves `CP16_SP2` at profile 3). Before you rerun, restore the
stations of step 3: the password `test1234test1234`, the original security profiles, and no pending boot. Otherwise a
later test inherits the change, typically as a refused login. A run that was stopped halfway may also leave a
transaction open in your CSMS (step 9): end it, or a later start with the same idToken may get ConcurrentTx.

**Check:** the checks of step 3 pass again.

---

## Troubleshooting

For any failure, run the test alone with `--log-messages` and compare the messages with the test description
([DEBUGGING.md](DEBUGGING.md)).

| Symptom | Likely cause |
|---|---|
| Most tests fail to connect (HTTP 401, or the connection closes) | The station is not registered with the ID from step 3, or its password or security profile differs |
| `CERTIFICATE_VERIFY_FAILED` | The server certificate is not issued by `TLS_CA_CERT`, or is not for the host in `CSMS_ADDRESS` (step 2) |
| TC_A_04 / TC_A_07 / 1.6 TC_086 / TC_087: a required TLS 1.2 cipher suite is not supported | The CSMS does not offer both an EC and an RSA server certificate (step 2) |
| A test fails right after "trigger" with connection refused / 404 / timeout | The trigger API endpoint is missing or not running at `CSMS_TRIGGER_ADDRESS` (step 7) |
| TC_C_50–52: `certificateStatus` is `CertChainError` | The CSMS does not trust `certs/v2g_root_ca.pem`, or cannot reach ports 19080–19082 (step 6) |
| TC_C_50: requests "that are not RFC 6960 OCSP requests", or the CSMS "did not ask about the contract certificate" | The CSMS's OCSP request is empty or malformed, or it asks only about other certificates than the contract certificate of the hash data (step 6) |
| A login fails in a test that passed before | The station state changed in an earlier test (step 10) |
| TC_I_01 times out waiting for CostUpdated | The CSMS sends no running cost after a periodic meter value (step 5) |

---

## Reference: all settings

Defaults are from `pytest.ini`. Override any of them with an environment variable of the same name.
[docs/csms_setup.yaml](docs/csms_setup.yaml) lists the ones that your CSMS has to match.

### Connection

| Variable | Default | Used by |
|---|---|---|
| `CSMS_ADDRESS` | `wss://localhost:9000` | All tests |
| `CSMS_ADDRESS_SP1`, `CSMS_ADDRESS_SP2`, `CSMS_ADDRESS_SP3` | empty: `CSMS_ADDRESS` | The address of each security profile, for a CSMS that serves them at different addresses (step 8) |
| `CSMS_ADDRESS_SP2_RSA`, `CSMS_ADDRESS_SP3_RSA` | empty: the address of the profile | The address of the RSA server certificate for security profile 2 and 3, for a CSMS that serves it at an address of its own: the TLS_RSA cipher suite handshakes of TC_A_04, TC_A_07, 1.6 TC_086 and TC_087 (step 8) |
| `CSMS_TRIGGER_ADDRESS` | `http://localhost:5001` | All tests that use the trigger API (step 7) |
| `CSMS_ACTION_TIMEOUT` | `30` | Seconds to wait for a CSMS-initiated action: A–I, K–O; 1.6 |
| `CSMS_CONNECT_ATTEMPTS` | `4` | How often a station tries to connect when the CSMS refuses the WebSocket handshake (OCPP-J 5.4): all tests, except those that check a refusal, which try once |
| `CSMS_CONNECT_BACKOFF` | `0.5` | Seconds before the second attempt, plus a random part; twice as long before every next one. A connection that a test expects your CSMS to refuse comes at least this long after the station's previous connection closed, so that your CSMS does not refuse it only because it still holds that connection. So does a password that a test stores for an offline station (`set-basic-auth-password`) |
| `CSMS_CLOSE_QUIET` | `0.5` | At the end of a test, the station goes on answering the CSMS until it has answered every request and nothing has come in or gone out for this many seconds, so that a request the CSMS sends right after the last message is still answered |
| `CSMS_CLOSE_MAX_WAIT` | `5` | The longest the station goes on answering at the end of a test |

### Stations and authentication

| Variable | Default | Used by |
|---|---|---|
| `CP201_SP1` | `CP201_SP1` | 2.0.1 A–P (security profile 1) |
| `CP201_SP2` | `CP202_SP2` | 2.0.1 A (security profile 2) |
| `CP201_SP3` | `CP202_SP3` | 2.0.1 A (security profile 3) |
| `CP16_SP1` | `CP16_SP1` | 1.6 (security profile 1) |
| `CP16_SP2` | `CP16_SP2` | 1.6 (security profile 2): TC_083 |
| `CP16_SP3` | `CP16_SP3` | 1.6 (security profile 3) |
| `BASIC_AUTH_CP_PASSWORD` | `test1234test1234` | All Basic Auth stations |

### ID tokens

| Variable | Default | Used by |
|---|---|---|
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | B–L, N; 1.6 |
| `VALID_ID_TOKEN_2`, `VALID_ID_TOKEN_TYPE_2` | `100000C39B`, `Central` | C, D |
| `VALID_IDTOKEN_IDTOKEN`, `VALID_IDTOKEN_TYPE` | `100000C01`, `Central` | O |
| `INVALID_ID_TOKEN`, `INVALID_ID_TOKEN_TYPE` | `AABBCC02`, `ISO14443` | C, E; 1.6 |
| `BLOCKED_ID_TOKEN`, `BLOCKED_ID_TOKEN_TYPE` | `100000C06`, `Central` | C; 1.6 |
| `EXPIRED_ID_TOKEN`, `EXPIRED_ID_TOKEN_TYPE` | `100000C07`, `Central` | C; 1.6 |
| `GROUP_ID` | `GROUP001` | C, H |
| `MASTERPASS_ID_TOKEN`, `MASTERPASS_ID_TOKEN_TYPE` | `MASTERC47`, `Central` | C: the master pass, in a group of its own at your CSMS (step 4) |
| `MASTERPASS_GROUP_ID` | `GROUP001` | 2.1 C: the masterPassGroupId that the 2.1 tests ask your CSMS to set. The 2.0.1 tests do not read it: your CSMS sets its own (step 4) |
| `EMAID_ID_TOKEN`, `EMAID_ID_TOKEN_TYPE` | `NLTZIC00000001`, `eMAID` | C |
| `LOCAL_LIST_VERSION` | `1` | D |

### Station hardware

| Variable | Default | Used by |
|---|---|---|
| `CONFIGURED_EVSE_ID` | `1` | B, E–L, N–P |
| `CONFIGURED_CONNECTOR_ID` | `1` | B, E–P; 1.6 |
| `CONFIGURED_CONNECTOR_TYPE` | `cType2` | B, H |
| `CONFIGURED_NUMBER_OF_EVSES` | `1` | A–C, F–H, J–L: every test that reports all connectors, and "all EVSE" |
| `CONFIGURED_NUMBER_PHASES` | `3` | B, K |

### Timing and metering

| Variable | Default | Used by |
|---|---|---|
| `TRANSACTION_DURATION` | `5` | E, F, G, H, J, L |
| `SAMPLED_METER_VALUES_INTERVAL` | `1` | I, J |
| `CLOCK_ALIGNED_METER_VALUES_INTERVAL` | `1` | J |
| `TX_ENDED_METER_VALUES_INTERVAL` | `1` | J |
| `CONFIGURED_EV_CONNECTION_TIMEOUT` | `5` | E (TC_E_39: seconds the station waits for the EV before it ends the transaction), B (TC_B_12, TC_B_13: the TxCtrlr.EVConnectionTimeOut that the station reports) |

### Smart charging (block K)

The values of the charging profiles that the K tests ask your CSMS to send. The tests check them in your CSMS's
requests.

| Variable | Default | Used by |
|---|---|---|
| `CONFIGURED_CHARGING_PROFILE_ID` | `1` | K |
| `CONFIGURED_STACK_LEVEL` | `0` | K |
| `CONFIGURED_CHARGING_PROFILE_PURPOSE` | `TxDefaultProfile` | K (TC_K_29–TC_K_36) |
| `CONFIGURED_CHARGING_RATE_UNIT` | `A` | K |
| `CONFIGURED_CHARGING_SCHEDULE_DURATION` | `300` | K |
| `CONFIGURED_RECURRENCY_KIND` | `Daily` | K (TC_K_19) |
| `CONFIGURED_CHARGING_LIMIT_SOURCE` | `CSO` | K (TC_K_34) |

### Firmware (block L)

| Variable | Default | Used by |
|---|---|---|
| `CONFIGURED_FIRMWARE_LOCATION` | `https://firmware.example.com/tzi/firmware-2.1.0.bin` | L (TC_L_17, TC_L_19, TC_L_20, TC_L_24): the location of the firmware in the PublishFirmwareRequests that the tests ask your CSMS to send |

### Display messages (block O)

| Variable | Default | Used by |
|---|---|---|
| `CONFIGURED_DISPLAY_MESSAGE_ID` | `1` | O: the id of the display message that the tests ask your CSMS to set, or that the station holds (Memory State) |
| `CONFIGURED_DISPLAY_MESSAGE_PRIORITY` | `NormalCycle` | O: its priority |
| `CONFIGURED_DISPLAY_MESSAGE_FORMAT` | `UTF8` | O: the format of its content |
| `CONFIGURED_DISPLAY_MESSAGE_STATE` | `Idle` | O (TC_O_01, TC_O_09, TC_O_18, TC_O_25): the state in which it is shown |

### Network profile (TC_A_19 and block B) and data transfer (block P)

| Variable | Default | Used by |
|---|---|---|
| `CONFIGURED_CONFIGURATION_SLOT` | `1` | A (TC_A_19), B |
| `CONFIGURED_MESSAGE_TIMEOUT` | `30` | A (TC_A_19), B |
| `CONFIGURED_OCPP_INTERFACE` | `Wired0` | A (TC_A_19), B |
| `CONFIGURED_SECURITY_PROFILE` | `2` | A (TC_A_19: 1 or 2, the profile it upgrades from), B |
| `CONFIGURED_VENDOR_ID` | `tzi.app` | P |
| `CONFIGURED_MESSAGE_ID` | `TestMessage` | P |

### Certificates (step 2)

| Variable | Default | Used by |
|---|---|---|
| `TLS_CA_CERT` | `certs/ca.pem` | A, 1.6, and every `wss://` connection |
| `TLS_CLIENT_CERT`, `TLS_CLIENT_KEY` | `certs/client.pem`, `certs/client.key` | A, 1.6 (security profile 3) |
| `TLS_INVALID_CLIENT_CERT`, `TLS_INVALID_CLIENT_KEY` | `certs/invalid_client.pem`, `certs/invalid_client.key` | A (TC_A_08) |
| `CONFIGURED_V2G_ROOT_CERT`, `CONFIGURED_V2G_SUB_CA_CERTS` | `certs/v2g_root_ca.pem`, `certs/contract_sub_ca.pem` | TC_A_12, TC_A_13; 2.1 TC_A_12, TC_A_112: the chain that your CSMS's V2G certificates are signed by (step 6) |
| `CONFIGURED_V2G20_ROOT_CERT`, `CONFIGURED_V2G20_SUB_CA_CERTS` | empty | 2.1 TC_A_112: the chain that your CSMS's V2G certificates of ISO 15118-20 are signed by, when it is not the one above (step 6) |
