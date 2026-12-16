# tzi-OCTT against CitrineOS: an example run

This run tests [CitrineOS](https://github.com/citrineos/citrineos-core) v2.1.0, an open-source CSMS for OCPP 1.6, 2.0.1 and 2.1.\
The Open Charge Alliance certified CitrineOS 1.5.1 for OCPP 2.0.1 (Core and Advanced Security profiles,
December 2024).\
The run shows how to test a CSMS that has no trigger API, and what the tests found.

## Result

Full runs of 2026-12-07, with tzi-OCTT a2ae9db:

| Suite | Passed | Failed | Skipped |
|---|---|---|---|
| OCPP 1.6 | 56 | 20 | |
| OCPP 2.0.1 | 238 | 16 | |
| OCPP 2.1 | 261 | 71 | 1 |

### Where the failures come from

Our analysis shows that 52 failures come from features missing in CitrineOS and 51 from bugs. 4 come from an expired
certificate of Hubject's test service, which CitrineOS uses for V2G certificates.

- **OCPP 1.6 (20 failures):** no reservations, and no certificate management or security log from the security
  extension. CitrineOS does not take over a new password, does not refuse a lower security profile after an upgrade,
  and cannot send SignedUpdateFirmware.
- **Missing OCPP 2.1 features (22):** tariff operations, priority charging, periodic event streams, DER control,
  battery swapping, a payment kiosk, transaction limits, and more.
- **Refused OCPP 2.1 values (17):** its 2.1 endpoints accept only 2.0.1 values, so CitrineOS cannot send what 2.1
  added, such as a Reset ImmediateAndResume or a Dynamic charging profile.
- **ISO 15118 (16):** wrong serial numbers in its OCSP requests, trust in Hubject's V2G roots only, certificate updates
  sent as installations, combined certificates signed outside the V2G hierarchy, and no count of remaining contracts
  for ISO 15118-20.
- **Smart charging (19):** schedule ids that collide in its database, ISO 15118-20 charging needs rejected, an EV
  schedule over its limits accepted, and three charging profile cases not handled.
- **Other (9):** no record of a station's security profile, no running cost after a reading without energy, a
  startDateTime added to display messages, no receipt service, failing QR code payments, and two more bugs.
- **Hubject (4):** the TLS certificate of Hubject's test service expired on 2026-12-06 at 23:59 UTC. TC_A_12 and
  TC_M_26 of 2.0.1 and of 2.1 fail on it; they passed the day before.

Each failing test, why it fails, and the evidence (logs, CitrineOS's source, the OCPP requirement):

- [FAILING_TESTS_1.6.md](FAILING_TESTS_1.6.md)
- [FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md)
- [FAILING_TESTS_2.1.md](FAILING_TESTS_2.1.md)

### Test counts

- **TC_A_04 and TC_A_06 (2.0.1 and 2.1) run twice**, once with security profile 2 and once with 3. They check the
  CSMS's TLS server: certificate, cipher suites, TLS versions. Their test case covers profile 2 or 3, and the OCTT
  runs it once, for the CSMS's profile. A CSMS can have a separate TLS listener per profile, as CitrineOS does (ports
  8443 and 8444), so tzi-OCTT checks both.
- **1.6 TC_085 gives two results:** its first two steps (a connection without credentials) are a separate test.
- **Extra test cases:** TC_A_13 of 2.0.1 (a combined certificate update) is not in the 2.0.1 test case document
  (edition 4). The 2.1 errata of 2026-09 removed TC_Q_102, which tzi-OCTT keeps but skips; that errata also added
  TC_A_111 and TC_A_112.
- **Missing from tzi-OCTT:** 1.6 TC_045_2 (Get Diagnostics - Upload Failed) and TC_053 (Use a reserved Connector with
  parentIdTag).

## How it works: simulating the operator

OCTT test cases are interactive. Many test a request that the CSMS sends on its own, so a person has to make the CSMS
send it (a Manual Action). tzi-OCTT does this through a trigger API that the CSMS implements
([CSMS_SETUP.md](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). CitrineOS has no trigger API, but its
operator REST API can do the same. So `bridge.py` serves the trigger API and has CitrineOS carry out each call:

```text
1. test      → bridge     POST /api/octt/2.0.1/CP201_SP1/call/Reset  {"type":"OnIdle"}
2. bridge    → CitrineOS  POST /ocpp/2.0.1/configuration/reset?identifier=CP201_SP1&callbackUrl=<bridge>/_cb/<token>
3. CitrineOS → station    ResetRequest                (OCPP WebSocket)
4. station   → CitrineOS  ResetResponse {"status":"Accepted"}
5. CitrineOS → bridge     POST /_cb/<token>  {"status":"Accepted"}
6. bridge    → test       200 {"status":"Accepted"}
```

- The bridge looks up CitrineOS's endpoint for each OCPP action in its OpenAPI document (`/docs/json`). Other
  triggers map to operator commands, such as setting a station's password or boot configuration.
- Some triggers take an operator's steps. `delete-certificate` has CitrineOS ask the station for its installed
  certificates of the type, and then delete the one the station reports. `set-master-pass-group-id` has CitrineOS set
  its master pass group on the station. With a SetNetworkProfileRequest, the bridge tells CitrineOS which of its
  WebSocket servers the profile's URL points to (`websocket-servers.json`), as its operator API asks
  (`websocketServerConfigId`): only then does CitrineOS record the profile, and refuse lower security profiles after
  an upgrade.
- It acts only as an operator would: every OCPP message the station gets comes from CitrineOS. If CitrineOS cannot do
  a trigger, the bridge answers 501 with the reason; if CitrineOS refuses it, 502 with its answer. Either way, the
  test fails at once.
- `provision.py` loads the test data of [docs/csms_setup.yaml](../../docs/csms_setup.yaml), which every CSMS under
  test gets, through CitrineOS's REST API and Hasura (GraphQL over its database): stations, passwords, serial
  numbers, ID tokens with their groups, the tariff, and the device model variables that CitrineOS would otherwise
  learn only from station reports. It also resets what tests change.
- `stack.sh` runs CitrineOS in Docker with tzi-OCTT's certificates (`docker-compose.override.yml`,
  `websocket-servers.json`). `citrineos.env` holds the test settings for CitrineOS.

## Running it

1. **Get CitrineOS** next to tzi-OCTT (or set `CITRINEOS_DIR` to your checkout):

   ```bash
   git clone --branch v2.1.0 https://github.com/citrineos/citrineos-core ../citrineos-core
   ```

2. **Start it**: the server, PostgreSQL, RabbitMQ and Hasura, without the Operator UI.

   ```bash
   adapters/citrineos/stack.sh up
   ```

3. **Load the test data** with the settings in `citrineos.env`. Repeat before every test run.

   ```bash
   set -a; source adapters/citrineos/citrineos.env; set +a
   .venv/bin/python adapters/citrineos/provision.py
   ```

4. **Start the bridge** in its own terminal. It logs each trigger, what CitrineOS did, and the station's answer
   (`bridge.py --help` lists the options).

   ```bash
   .venv/bin/python adapters/citrineos/bridge.py
   ```

5. **Run tests** in the shell of step 3, one suite per pytest session:

   ```bash
   .venv/bin/pytest -v -p no:warnings ./1.6
   .venv/bin/pytest -v -p no:warnings ./2.1/B
   ```

`adapters/citrineos/stack.sh down` stops CitrineOS. Its database stays in the CitrineOS checkout
(`apps/ocpp-server/data/`); delete that directory to start fresh.

### What the setup adds to CitrineOS

- **WebSocket listeners per security profile.** Profile 1 has no TLS in OCPP, so it uses port 8082 without TLS.
  Profiles 2 and 3 use 8443 and 8444, with the EC server certificate from `certs/`. The cipher suite tests also need
  an RSA certificate (A00.FR.318: "The CSMS will have to provide 2 different certificates"). CitrineOS takes one
  certificate per port, so 8445 (profile 2) and 8446 (profile 3) serve the RSA one. `CSMS_ADDRESS_SP2_RSA` and
  `CSMS_ADDRESS_SP3_RSA` point the TLS_RSA handshakes there. The listeners are in `websocket-servers.json`, which is
  CitrineOS's `apps/ocpp-server/src/assets/websocket-servers.json` (citrineos-core v2.1.0,
  [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)), changed for the tests: without its
  unauthenticated server, with tzi-OCTT's certificates, and with the two ports for the RSA certificate.
- **A port forwarder for the tests' mock services.** The tests run their OCSP responder and CPS proxy on this
  machine's `localhost` (ports 19080 - 19082). Inside CitrineOS's container, `localhost` is the container itself.
  `test-system-ports`, a small socat container on CitrineOS's network, forwards those ports to this machine. It
  shares the network of the `citrine` container, and a restart of that container alone cuts it off: run
  `stack.sh up` after one, which restarts the forwarder too.
- **The master pass in a group of its own.** `provision.py` puts `MASTERC47` alone in `MASTERPASS01`, as
  [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it (C16.FR.03), and `set-master-pass-group-id` sets that
  group on the station, in 2.0.1 and 2.1. Until 2026-12-16 the master pass was in `GROUP001`, the group of the valid
  idTokens, because the 2.1 TC_C_48 and TC_C_49 then wanted the valid idToken in the master pass group; they now
  follow the specification, as 2.0.1 does (part 4 of [2.1/OPEN_QUESTIONS.md](../../2.1/OPEN_QUESTIONS.md)). The
  [result](#result) is of a run before that change.
- **Hubject's V2G root.** CitrineOS gets its V2G certificates signed by Hubject's test PKI only. So `citrineos.env`
  sets the "configured V2G certificate chain" of TC_A_12 and TC_A_112 (`CONFIGURED_V2G_ROOT_CERT`) to Hubject's root,
  `certs/hubject_v2g_root_ca_qa_g1.pem`: C=DE, O=Hubject GmbH, DC=V2G, CN=V2G Root CA QA G1, valid until 2059, SHA-256
  fingerprint `4E:05:B8:92:2D:43:92:3C:DF:20:B2:02:CD:D0:D8:49:77:0B:50:03:8C:39:F1:04:F5:06:D7:F1:03:0F:F8:09`. It
  comes from Hubject's test service (`https://open.plugncharge-test.hubject.com/.well-known/cpo/cacerts`), as
  CitrineOS's does.
- **A VAT number that VIES knows.** CitrineOS checks VAT numbers with the EU's VIES service, so `citrineos.env` sets
  `VALID_VAT_NUMBER` to a registered one: Google Ireland Limited's (`IE6388047V`).

| Port | Service |
|---|---|
| 8080 | CitrineOS REST API (Swagger UI at `/docs`) |
| 8082 | WebSocket, security profile 1 (Basic Auth, no TLS): `CSMS_ADDRESS_SP1` |
| 8443, 8444 | WebSocket, security profiles 2 and 3, EC server certificate: `CSMS_ADDRESS`, `CSMS_ADDRESS_SP3` |
| 8445, 8446 | WebSocket, security profiles 2 and 3, RSA server certificate: `CSMS_ADDRESS_SP2_RSA`, `CSMS_ADDRESS_SP3_RSA` |
| 8090 | Hasura GraphQL, which reads and writes the CitrineOS database |
| 5432, 5672, 15672 | PostgreSQL, RabbitMQ and its management UI |
| 5101 | The bridge: `CSMS_TRIGGER_ADDRESS` |

## Known limitations

These come from CitrineOS and affect how the tests run.

- **Reconnects.** CitrineOS refuses a station's new connection while it still holds the old one, which it releases a
  moment after the station closes it ("New connection attempted for already connected identifier"). A test station
  that reconnects at once is refused and retries, as OCPP-J 5.4 requires (`CSMS_CONNECT_ATTEMPTS`,
  `CSMS_CONNECT_BACKOFF`); the test log shows "trying again". A test that checks that the CSMS refuses a connection
  (TC_A_19, for example) first waits `CSMS_CONNECT_BACKOFF` seconds after the station's last connection closed, so
  that CitrineOS does not refuse it only for this reason.
- **A cut-short 401 on its TLS listeners.** CitrineOS writes the 401 that refuses a WebSocket handshake in pieces, and
  closes the socket at once. On ports 8443 and 8444 only the status line arrives, which the test station cannot read
  ("did not receive a valid HTTP response"). On port 8082 the whole 401 arrives, so the tests that check for a 401
  (TC_A_02, TC_A_03, 1.6 TC_085) connect there with profile 1.
- **It answers a trigger before storing the station's answer.** A Manual Action right after another may find
  CitrineOS without what the station just reported. TC_B_08 of 2.1, and sometimes TC_B_08 and TC_N_18 of 2.0.1, fail
  on this.
- **One outstanding request per station, even across connections.** A request the station never answered holds up
  its next requests, even on a new connection, until it times out (20 s). The tests answer every request; only one
  that CitrineOS sends as a test ends (a CostUpdated, say) can go unanswered and delay the next test.
