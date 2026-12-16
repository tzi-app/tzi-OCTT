# tzi-OCTT against EVtivity CSMS: an example run

This run tests [EVtivity CSMS](https://github.com/EVtivity/evtivity-csms) v0.1.53, a source-available CSMS for OCPP
1.6, 2.0.1 and 2.1.\
The run shows how to test a CSMS that has no trigger API, and what the tests found.

EVtivity is licensed under the Business Source License 1.1. Its Additional Use Grant always permits running it "in
local, staging, or CI/CD environments for developing, testing, debugging, or evaluating the software", which is what
this adapter does. The adapter holds none of EVtivity's code or files: it runs EVtivity from a checkout of its
repository and uses its REST API, as an operator does. EVtivity is a trademark of EVtivity; this adapter is not
affiliated with or endorsed by it.

## Result

Full runs of 2026-12-14, with the tzi-OCTT and the adapter of this commit:

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| OCPP 1.6 | 73 | 3 | |
| OCPP 2.0.1 | 235 | 19 | |
| OCPP 2.1 | 285 | 47 | 1 |

### Where the failures come from

Our analysis shows that 52 of the 69 failures come from features missing in EVtivity and 14 from bugs. 3 come from
the setup here.

- **Security:** no RSA server certificate, so no TLS_RSA cipher suites. A person, not the CSMS, signs the stations'
  certificates: EVtivity keeps each CSR until an operator uploads the signed certificate. In 2.1, network profiles
  only within EVtivity's own security profile upgrade.
- **Connection and boot:** HTTP 400 for a subprotocol it does not support, where OCPP-J has the CSMS complete the
  handshake and close; no Pending boot for a station that EVtivity has accepted. In 2.1, no TxProfile again after a
  transaction resumes.
- **Authorization:** no groups of ID tokens (GroupId, master pass). In 2.1, no receipt URL, QR codes only with a
  secret and URL of EVtivity's own, and a VAT number validation without the evseId of the request.
- **OCPP 2.1 transactions and smart charging:** no limits for a transaction (E16), no Dynamic charging profiles, no
  charging profile id of its own, no NotifyAllowedEnergyTransfer, never Rejected for an energy transfer mode, an
  answer to an EV's charging needs that depends on the timing of the station, and a setting that takes up to a
  minute to apply.
- **Other:** ClearVariableMonitoring not split by the station's limit. Setup: an ISO 15118 contract update only for
  contracts EVtivity issued, and a log server with a self-signed certificate.

Each failing test, why it fails, and the evidence (logs, EVtivity's source, the OCPP requirement):

- [FAILING_TESTS_1.6.md](FAILING_TESTS_1.6.md)
- [FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md)
- [FAILING_TESTS_2.1.md](FAILING_TESTS_2.1.md)

### Test counts

- **TC_A_04 and TC_A_06 (2.0.1 and 2.1) run twice**, once with security profile 2 and once with 3. They check the
  CSMS's TLS server: certificate, cipher suites, TLS versions. Their test case covers profile 2 or 3, and the OCTT runs
  it once, for the CSMS's profile. A CSMS can have a separate TLS listener per profile, so tzi-OCTT checks both. On
  EVtivity both runs reach the same listener, port 8443.
- **1.6 TC_085 gives two results:** its first two steps (a connection without credentials) are a separate test.
- **Extra test cases:** TC_A_13 of 2.0.1 (a combined certificate update) is not in the 2.0.1 test case document
  (edition 4). The 2.1 errata of 2026-09 removed TC_Q_102, which tzi-OCTT keeps but skips; that errata also added
  TC_A_111 and TC_A_112.
- **Missing from tzi-OCTT:** 1.6 TC_045_2 (Get Diagnostics - Upload Failed) and TC_053 (Use a reserved Connector with
  parentIdTag).

## How it works: simulating the operator

OCTT test cases are interactive. Many test a request that the CSMS sends on its own, so a person has to make the CSMS
send it (a Manual Action). tzi-OCTT does this through a trigger API that the CSMS implements
([CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). EVtivity has no trigger API, but its
operator REST API can do the same. So `bridge.py` serves the trigger API and has EVtivity carry out each call:

```text
1. test     → bridge    POST /api/octt/2.0.1/CP201_SP1/call/Reset  {"type":"OnIdle"}
2. bridge   → EVtivity  POST /v1/ocpp/commands/v21/Reset  {"stationId":"CP201_SP1","type":"OnIdle"}
3. EVtivity → station   ResetRequest                (OCPP WebSocket)
4. station  → EVtivity  ResetResponse {"status":"Accepted"}
5. EVtivity → bridge    200 {"status":"accepted","response":{"status":"Accepted"}}
6. bridge   → test      200 {"status":"Accepted"}
```

- EVtivity answers a command once the station has answered it, so the bridge passes the station's response on; a
  CALLERROR, which EVtivity reports as a failed command, is an answer too. Its OCPP 2.1 command routes serve OCPP
  2.0.1 stations too, for the actions both versions define. The bridge signs in as EVtivity's operator account
  (`admin@evtivity.local`).
- Some triggers take an operator's steps, the way EVtivity has an operator do them:
  - **Passwords** go through EVtivity's credentials routes only (its command API refuses them).
    `update-basic-auth-password` and a 1.6 ChangeConfiguration of `AuthorizationKey` have EVtivity generate a
    password, send it and keep it once the station accepts it (`rotate-credentials`); `set-basic-auth-password` stores
    one (`credentials`).
  - **A 1.6 ChangeConfiguration of `SecurityProfile`** goes through EVtivity's security profile upgrade, the only way
    EVtivity records a new profile. It sends the ChangeConfiguration and then a Hard reset itself (1.6 TC_083).
  - **`delete-certificate`** has EVtivity ask the station for its installed certificates of the type, and then delete
    the one the station reports. **`set-master-pass-group-id`** has EVtivity set the master pass group of
    [docs/csms_setup.yaml](../../docs/csms_setup.yaml), `MASTERPASS01`, on the station.
  - **`set-pending-boot`** approves the station (`pending: false`). EVtivity answers BootNotification Pending only for
    a station that waits for approval, and an operator cannot move an accepted station back to that, so
    `pending: true` is answered 501.
  - **Payments.** `kiosk-payment-authorized` is the payment terminal reporting an authorized payment to EVtivity
    (`POST /v1/ad-hoc-payments`), which then starts the transaction. `qr-code-payment` has EVtivity's driver portal
    check the URL, and for a valid one reports the payment the same way.
  - **`driver-tariff`** gives the driver of the idToken a pricing group with the tariff's prices.
    **`provide-charging-profiles`** switches EVtivity's setting `smartCharging.iso15118Enabled`, which counts for all
    stations. **`get-log`** sends GetLog for an upload to the file receiver of EVtivity's Docker Compose file, its log
    server for station uploads.
- It acts only as an operator would: every OCPP message the station gets comes from EVtivity. If EVtivity cannot do
  a trigger, the bridge answers 501 with the reason; if EVtivity refuses it, the bridge passes its error status and
  answer on. Either way, the test fails at once.
- `provision.py` loads the test data of [docs/csms_setup.yaml](../../docs/csms_setup.yaml), which every CSMS under
  test gets, through EVtivity's REST API: stations, passwords, client certificates, a driver with the ID tokens, the
  tariff, Plug and Charge, and a few settings. It also resets what tests change.
- `stack.sh` runs EVtivity's own Docker Compose file, with `docker-compose.override.yml` for tzi-OCTT's certificates
  and a port forwarder. `evtivity.env` holds the test settings for EVtivity.

## Running it

1. **Get EVtivity** next to tzi-OCTT (or set `EVTIVITY_DIR` to your checkout):

   ```bash
   git clone --branch v0.1.53 https://github.com/EVtivity/evtivity-csms ../evtivity-csms
   ```

2. **Start it**: the API, the OCPP server, the worker, PostgreSQL, Redis and the file receiver, without the
   dashboards and EVtivity's station simulator. The first start builds the images from the checkout (EVtivity
   publishes none), which takes a few minutes.

   ```bash
   adapters/evtivity/stack.sh up
   ```

3. **Load the test data** with the settings in `evtivity.env`. Repeat before every test run. After a change of
   EVtivity's settings it waits a minute, until EVtivity's OCPP server has read them.

   ```bash
   set -a; source adapters/evtivity/evtivity.env; set +a
   .venv/bin/python adapters/evtivity/provision.py
   ```

4. **Start the bridge** in its own terminal. It logs each trigger and EVtivity's answer (`bridge.py --help` lists
   the options).

   ```bash
   .venv/bin/python adapters/evtivity/bridge.py
   ```

5. **Run tests** in the shell of step 3, one suite per pytest session:

   ```bash
   .venv/bin/pytest -v -p no:warnings ./1.6
   .venv/bin/pytest -v -p no:warnings ./2.1/B
   ```

`adapters/evtivity/stack.sh down` stops EVtivity. Its database stays in the Docker volume `evtivity_pgdata`; remove
the volume to start fresh. EVtivity's Docker Compose file publishes ports 8443 and 9229, as the CitrineOS adapter's
stack does: stop one stack before starting the other.

### What the setup adds to EVtivity

- **tzi-OCTT's server certificate** on EVtivity's one TLS port, 8443, for security profiles 2 and 3, and its CA for
  the stations' client certificates (`OCPP_TLS_CERT`, `OCPP_TLS_KEY`, `OCPP_TLS_CA`).
- **The client certificate of the tests for the stations that use security profile 3.** EVtivity accepts a client
  certificate only from a station that accepted it in a CertificateSignedRequest from EVtivity: it keeps the
  certificates it sent as the station's own. So `provision.py` connects each of these stations once with security
  profile 1, has EVtivity send it `certs/client.pem` through its command API, and accepts it. These are the stations
  of profile 3, and those of profile 2 that tests upgrade to profile 3.
- **A test driver for the ID tokens.** EVtivity stops a session that no driver, guest or roaming partner pays for
  ("Anonymous session ... stopping"). The test tokens are the test driver's cards. EVtivity has no token groups, so
  `GROUP001` and `MASTERPASS01` are plain tokens.
- **The tariff as a pricing group.** EVtivity prices a session with the pricing group of the driver, the fleet, the
  station, the site or its default one, in that order. `provision.py` makes a pricing group with the tariff of
  [docs/csms_setup.yaml](../../docs/csms_setup.yaml) as its only tariff, a price per kWh, assigns it to the stations
  that the file gives the tariff, and sets EVtivity's company currency to the tariff's currency.
- **Plug and Charge with EVtivity's own contract service.** `provision.py` turns Plug and Charge on with EVtivity's
  local contract CA (`pnc.provider` `local`), installs the tests' V2G root and OEM roots (and the OEM sub-CA, which an
  ISO 15118-2 request does not carry), and gives the test driver a contract for the PCID of the tests' EV
  (`TZIOCTTPCID000001`). EVtivity signs the stations' V2G certificates with its contract CA, which has a V2G root for
  ISO 15118-2 and one for ISO 15118-20. `provision.py` writes them to `.runtime/evtivity_v2g_root.pem` and
  `.runtime/evtivity_v2g20_root.pem`, which `evtivity.env` names as the configured V2G roots
  (`CONFIGURED_V2G_ROOT_CERT` for TC_A_12, `CONFIGURED_V2G20_ROOT_CERT` for TC_A_112 of 2.1).
- **The tests' OCSP responders.** They run on this machine's `localhost` (ports 19080 - 19082), and the tests and the
  certificates name them so. Inside EVtivity's OCPP container, `localhost` is the container itself:
  `test-system-ports`, a small socat container on its network, forwards those ports to this machine.
  `provision.py` allows `localhost` as an OCSP host (`pnc.ocsp.allowedPrivateHosts`).
- **No messages of EVtivity's own on the stations' displays** (`stationMessage.enabled` off). EVtivity shows prices
  and session messages on a station's display unasked, and keeps them for a station that is offline; the tests would
  get them in later tests.
- **The registration policy `approval-required`** (EVtivity's default), under which a station that is not approved
  yet boots Pending. `provision.py` approves the test stations.

| Port | Service |
|---|---|
| 7102 | EVtivity REST API (Swagger UI at `/docs`, OpenAPI document at `/docs/json`) |
| 7103 | WebSocket, security profile 1 (Basic Auth, no TLS): `CSMS_ADDRESS_SP1` |
| 8443 | WebSocket, security profiles 2 and 3, EC server certificate: `CSMS_ADDRESS` |
| 7112, 7113 | File receiver of EVtivity's Docker Compose file, HTTP and HTTPS: the log server of `get-log` |
| 5433, 6379 | PostgreSQL and Redis, on this machine only |
| 5201 | The bridge: `CSMS_TRIGGER_ADDRESS` |

## Known limitations

These come from EVtivity and affect how the tests run.

- **Requests for a station that is not connected wait for it.** EVtivity keeps a request for a station that is not
  connected, and sends it when the station connects again, in a later test. The bridge answers such a trigger with
  409. EVtivity's API cannot drop the request.
- **Settings take up to a minute.** EVtivity's OCPP server reads its settings again after a minute. `provision.py`
  waits that long after a change; `provide-charging-profiles` changes a setting while a test runs.
- **One TLS port with one certificate.** EVtivity serves security profiles 2 and 3 on port 8443 with one server
  certificate, so the handshakes with the TLS_RSA cipher suites fail (see the results).
- **An EV's ISO 15118-20 contracts come in turn over 5 minutes.** EVtivity counts the contracts it delivered to an EV
  in the last 5 minutes to choose the next one and the number of remaining ones. TC_M_100 (2.1) expects the count to
  start at the first contract: run it again only 5 minutes after its last run.
