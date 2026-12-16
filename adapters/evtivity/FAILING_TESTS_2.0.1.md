# Why OCPP 2.0.1 tests fail against EVtivity CSMS

In the full run of 2026-12-14 (13:44 - 13:53) against EVtivity v0.1.53, with the tzi-OCTT and the adapter of this
commit, 235 of the 254 OCPP 2.0.1 test results pass and 19 fail. 18 fail on EVtivity: 16 on features it lacks and 2 on
bugs. 1 fails on the setup: the tests' contract certificate comes from their own CA, and EVtivity updates only
contracts that it issued. None fails on tzi-OCTT. The [README](README.md#result) sums up the three suites.

A reason has the same number in the three reports; this one has the reasons of the 2.0.1 suite. They give the
evidence: the bridge log, the EVtivity log (`docker logs evtivity-ocpp-1`), EVtivity's source (paths under `packages/`
of evtivity-csms v0.1.53), the OCPP 2.0.1 specification (Part 2 and Part 4) and its test cases (Part 6).

| Test | Name | Fails at | Reason | Kind |
|---|---|---|---|---|
| TC_A_04 (profile 2) | TLS - server-side certificate - Valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_A_04 (profile 3) | TLS - server-side certificate - Valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_A_07 | TLS - Client-side certificate - valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_A_11 | Update Charging Station Certificate by request of CSMS - Success - Charging Station Certificate | Step 5, the CertificateSignedRequest | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_A_13 | Update Charging Station Certificate by request of CSMS - Success - Combined Certificate | Step 5, the CertificateSignedRequest | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_A_14 | Update Charging Station Certificate by request of CSMS - Invalid certificate | Step 5, the CertificateSignedRequest | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_A_19 | Upgrade Charging Station Security Profile - Accepted | The CertificateSignedRequest of the certificate for profile 3 | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_B_02 | Cold Boot Charging Station - Pending | The Manual Action before step 1 (set-pending-boot) | 3. No Pending for an accepted station | Missing in EVtivity |
| TC_B_30 | Cold Boot Charging Station - Pending/Rejected - SecurityError | The Manual Action before step 1 (set-pending-boot) | 3. No Pending for an accepted station | Missing in EVtivity |
| TC_B_31 | Cold Boot Charging Station - Pending/Rejected - TriggerMessage | The Manual Action before step 1 (set-pending-boot) | 3. No Pending for an accepted station | Missing in EVtivity |
| TC_C_39 | Authorization by GroupId - Success | Step 2, AuthorizeResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_40 | Authorization by GroupId - Success with Local Authorization List | Step 2, TransactionEventResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_43 | Authorization by GroupId - Invalid status with Local Authorization List | Step 2, TransactionEventResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_47 | Stop Transaction with a Master Pass - With UI - All transactions | Step 4, AuthorizeResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_48 | Stop Transaction with a Master Pass - With UI - With UI - Specific transactions | Step 4, AuthorizeResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_49 | Stop Transaction with a Master Pass - Without UI | Step 4, AuthorizeResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_B_58 | WebSocket Subprotocol validation | Step 2, the answer to the HTTP upgrade | 15. HTTP 400 for a subprotocol it does not support | EVtivity bug |
| TC_N_18 | Clear Monitoring - Too many elements | Step 1, the ClearVariableMonitoringRequests | 16. One ClearVariableMonitoringRequest, whatever the station's limit | EVtivity bug |
| TC_M_28 | Certificate Update EV - Success | Step 2, Get15118EVCertificateResponse | 19. Updates only contracts of its own CA | Setup |

## 1. One server certificate: no TLS_RSA cipher suites

**Tests:** TC_A_04 (with profile 2 and with 3) and TC_A_07; in 1.6, TC_086 and TC_087.

**What happened:** the TLS handshakes with TLS_RSA_WITH_AES_128_GCM_SHA256 failed ("Required TLS 1.2 cipher not
supported: AES128-GCM-SHA256, ... handshake failure"); those with the ECDHE_ECDSA cipher suites succeeded.

**Why:** A00.FR.318 requires four cipher suites, two of them TLS_RSA, and notes: "The CSMS will have to provide 2
different certificates to support both cipher suites." EVtivity's OCPP server has one TLS listener, with one server
certificate and key (`OCPP_TLS_CERT`, `OCPP_TLS_KEY`; `ocpp/src/start.ts`, the HTTPS server in
`ocpp/src/server/ocpp-server.ts`). With the EC certificate of tzi-OCTT, a client that offers only TLS_RSA cipher suites
gets no handshake. With an RSA certificate, the ECDSA suites would fail instead.

## 2. A person signs the stations' certificates

**Tests:** TC_A_11, TC_A_13, TC_A_14 and TC_A_19. TC_A_19 needs a certificate for security profile 3 first, and asks
for it as TC_A_11 does.

**What happened:** EVtivity accepted the SignCertificateRequest, and no CertificateSignedRequest followed ("The CSMS
sent no CertificateSignedRequest within 30 s"). EVtivity logged "CSR queued for manual signing; operator will dispatch
CertificateSigned".

**Why:** with its PKI providers `manual` and `local`, EVtivity keeps a station's CSR until an operator signs it: the
operator uploads the signed certificate chain (`POST /v1/pnc/csr-requests/{id}/sign`), and EVtivity then sends the
CertificateSignedRequest (`ocpp/src/handlers/v2_1/sign-certificate.handler.ts`). Only the provider `hubject` signs at
once, with Hubject's PKI. OCPP allows that ("The CSMS SHOULD NOT sign the certificate itself, but instead forwards the
CSR to a dedicated certificate authority server", A02.FR.04), but the test case has no Manual Action between the
SignCertificateRequest and the CertificateSignedRequest: the CSMS sends it within the test's time. A V2G certificate
(TC_A_12) passes: EVtivity's local contract CA signs it at once.

## 3. No Pending for an accepted station

**Tests:** TC_B_02, TC_B_30 and TC_B_31.

**What happened:** the bridge answered `set-pending-boot` (`pending: true`) with 501.

**Why:** EVtivity answers a BootNotification Pending only for a station that waits for an operator's approval
(onboarding status `pending`, registration policy `approval-required`; `ocpp/src/handlers/boot-status.ts`). Its
operator moves of that status are approve (pending to accepted), reject (pending to blocked) and unblock (blocked to
pending) (`api/src/services/station-onboarding.service.ts`): no move takes an accepted station back to pending, so the
test station cannot get a Pending boot. B02.FR.01 lets the CSMS use the Pending state to read and set the station's
configuration first; EVtivity does not offer that for a station it accepted.

## 4. No groups of ID tokens

**Tests:** TC_C_39, TC_C_40, TC_C_43 (authorization by GroupId) and TC_C_47, TC_C_48, TC_C_49 (master pass).

**What happened:** EVtivity answered each AuthorizeRequest and TransactionEventRequest with the idToken itself as
`groupIdToken`: `100000C39B` and `AABBCC01` where the tests expect their group `GROUP001`, and `MASTERC47` where they
expect the master pass group that step 1 set (`GROUP001`).

**Why:** "IdTokens that are part of the same group for authorization purposes SHALL have a common group identifier in
the optional groupIdToken element in IdTokenInfo" (C09.FR.02). EVtivity has no groups of ID tokens: its
AuthorizeResponse "echoes the token as groupIdToken" (`ocpp/src/authorization/authorize-context.ts`). So two cards of
a group do not share a group identifier, and no idToken belongs to a master pass group.

In 2.1, TC_C_48 stops one step earlier: its station authorizes the valid idToken while that idToken has a
transaction of its own on EVSE 1, and EVtivity answered ConcurrentTx. EVtivity allows one session at a time per card
unless an operator allows more; OCPP allows that answer (`ConcurrentTx`: "The IdToken is already involved in another
transaction and multiple transactions are not allowed"). Since 2026-12-16, after this run, the 2.1 TC_C_48 authorizes
the master pass idToken instead, as the 2.0.1 test does (part 4 of
[2.1/OPEN_QUESTIONS.md](../../2.1/OPEN_QUESTIONS.md)), so it depends on the master pass group as TC_C_47 and TC_C_49 do.

## 15. HTTP 400 for a subprotocol it does not support

**Tests:** TC_B_58; in 1.6, TC_088.

**What happened:** EVtivity refused the HTTP upgrade of a station that offered only an unsupported subprotocol with
HTTP 400 ("Connection rejected: no supported OCPP subprotocol offered").

**Why:** OCPP 2.0.1 Part 4, section 3.2: "If the CSMS does not agree to using one of the subprotocols offered by the
client, it MUST complete the WebSocket handshake with a response without a Sec-WebSocket-Protocol header and then
immediately close the WebSocket connection." OCPP-J 1.6 says the same. EVtivity refuses before the handshake on
purpose: its code cites the test case ("OCTT TC_B_58 step 2: the CSMS does not upgrade the connection",
`ocpp/src/server/ocpp-server.ts`, `verifyClient`). tzi-OCTT follows the specification here, which leads over the
wording of the test case.

## 16. One ClearVariableMonitoringRequest, whatever the station's limit

**Test:** TC_N_18.

**What happened:** the test had EVtivity read the station's `ItemsPerMessage` for ClearVariableMonitoring, and then
clear four monitors, more than that limit. EVtivity sent one ClearVariableMonitoringRequest with all four ("Expected
two or more ClearVariableMonitoringRequests for 4 ids, got 1").

**Why:** "The CSMS SHALL NOT put more id elements in a ClearVariableMonitoringRequest than reported by the Charging
Station via: ItemsPerMessageClearVariableMonitoring and BytesPerMessageClearVariableMonitoring" (N06.FR.04). EVtivity
splits GetVariablesRequests by the station's limit (B06.FR.05; `api/src/routes/ocpp-commands.ts`), but its command
API sends a ClearVariableMonitoringRequest as the operator gives it.

## 19. Updates only contracts of its own CA

**Test:** TC_M_28.

**What happened:** EVtivity answered the Get15118EVCertificateRequest with status Failed. Its log: "Contract
certificate to update was not issued by the local contract CA".

**Why:** with `pnc.provider` `local`, EVtivity is the contract certificate provisioning service itself, and it
updates only contract certificates that its own contract CA issued
(`ocpp/src/services/pki/local-contract-provider.ts`). The ISO 15118-2 CertificateUpdateReq of the test is a sample
that tzi-OCTT commits (`certs/ev_certificate_requests.json`); it carries the contract certificate of the tests
(`certs/contract_leaf.pem`, from their own MO sub-CA). EVtivity's other providers forward to Hubject, whose test
service does not know the tests' contract either. The installation of a new contract (TC_M_26) passes.
