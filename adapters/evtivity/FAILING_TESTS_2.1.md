# Why OCPP 2.1 tests fail against EVtivity CSMS

In the full run of 2026-12-14 (13:53 - 14:14) against EVtivity v0.1.53, with the tzi-OCTT and the adapter of this
commit, 285 of the 333 OCPP 2.1 test results pass, 47 fail and 1 is skipped (TC_Q_102, which the errata of 2026-09
removed). 45 fail on EVtivity: 34 on features it lacks and 11 on bugs. 2 fail on the setup. None fails on tzi-OCTT.
The [README](README.md#result) sums up the three suites.

A reason has the same number in the three reports; this one has the reasons of the 2.1 suite. Reasons 1 - 4, 15, 16
and 19 are described in [FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md): EVtivity handles OCPP 2.0.1 and 2.1 alike
there. The evidence comes from the bridge log, the EVtivity log (`docker logs evtivity-ocpp-1`), EVtivity's source
(paths under `packages/` of evtivity-csms v0.1.53), the OCPP 2.1 specification (Part 2 and Part 4) and its test cases,
and part 3 of [2.1/OPEN_QUESTIONS.md](../../2.1/OPEN_QUESTIONS.md).

| Test | Name | Fails at | Reason | Kind |
|---|---|---|---|---|
| TC_A_04 (profile 2) | TLS - server-side certificate - Valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_A_04 (profile 3) | TLS - server-side certificate - Valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_A_07 | TLS - Client-side certificate - valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_A_11 | Update Charging Station Certificate by request of CSMS - Success - Charging Station Certificate | Step 5, the CertificateSignedRequest | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_A_111 | Update Charging Station Certificate by request of CSMS - Success - Charging Station Certificate - with requestId | Step 5, the CertificateSignedRequest | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_A_14 | Update Charging Station Certificate by request of CSMS - Invalid certificate | Step 5, the CertificateSignedRequest | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_A_19 | Upgrade Charging Station Security Profile - Accepted | The CertificateSignedRequest of the certificate for profile 3 | 2. A person signs the stations' certificates | Missing in EVtivity |
| TC_B_02 | Cold Boot Charging Station - Pending | The Manual Action before step 1 (set-pending-boot) | 3. No Pending for an accepted station | Missing in EVtivity |
| TC_B_30 | Cold Boot Charging Station - Pending/Rejected - SecurityError | The Manual Action before step 1 (set-pending-boot) | 3. No Pending for an accepted station | Missing in EVtivity |
| TC_B_31 | Cold Boot Charging Station - Pending/Rejected - TriggerMessage | The Manual Action before step 1 (set-pending-boot) | 3. No Pending for an accepted station | Missing in EVtivity |
| TC_C_39 | Authorization by GroupId - Success | Step 2, AuthorizeResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_40 | Authorization by GroupId - Success with Local Authorization List | Step 2, TransactionEventResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_43 | Authorization by GroupId - Invalid status with Local Authorization List | Step 2, TransactionEventResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_47 | Stop Transaction with a Master Pass - With UI - All transactions | Step 4, AuthorizeResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_48 | Stop Transaction with a Master Pass - With UI - With UI - Specific transactions | Step 2, AuthorizeResponse (ConcurrentTx) | 4. No groups of ID tokens | Missing in EVtivity |
| TC_C_49 | Stop Transaction with a Master Pass - Without UI | Step 4, AuthorizeResponse | 4. No groups of ID tokens | Missing in EVtivity |
| TC_B_100 | Set new NetworkConnectionProfile - Identity and password | Step 1, the SetNetworkProfileRequest | 5. Network profiles only within its security profile upgrade | Missing in EVtivity |
| TC_B_105 | Set new NetworkConnectionProfile - Add new NetworkConfiguration using SetVariables | The Manual Action (set-network-configuration) | 5. Network profiles only within its security profile upgrade | Missing in EVtivity |
| TC_B_116 | Reset ImmediateAndResume - With Ongoing Transaction and SmartCharging - resuming energytransfer | The SetChargingProfileRequest after TxResumed | 6. No TxProfile again after a transaction resumes | Missing in EVtivity |
| TC_E_117 | Set Charging Profile - Resuming transaction after interruption - TxResumptionTimeout not expired - TxAllowEnergyTransferResumption is true | The SetChargingProfileRequest after TxResumed | 6. No TxProfile again after a transaction resumes | Missing in EVtivity |
| TC_C_118 | Settlement at end of transaction - settled by CS, receipt by CSMS | NotifySettlementResponse | 7. No receipt URL | Missing in EVtivity |
| TC_C_131 | Ad hoc payment via static or dynamic QR code - success | Step 1, the RequestStartTransactionRequest | 8. QR codes with a secret and URL of its own | Missing in EVtivity |
| TC_E_102 | Transactions with fixed cost, energy or time - CSMS and CS both specify limits | The Manual Action (set-transaction-limit) | 9. No limit for a transaction | Missing in EVtivity |
| TC_E_109 | Transactions with fixed cost, energy or time - CSMS calculates costs and specifies cost limit | The Manual Action (set-transaction-limit) | 9. No limit for a transaction | Missing in EVtivity |
| TC_E_110 | Transactions with fixed cost, energy or time - CSMS specifies energy limit | The Manual Action (set-transaction-limit) | 9. No limit for a transaction | Missing in EVtivity |
| TC_E_111 | Transactions with fixed cost, energy or time - CSMS specifies time limit | The Manual Action (set-transaction-limit) | 9. No limit for a transaction | Missing in EVtivity |
| TC_K_109 | EMS Control - Set Charging Profile - MaxExternalConstraintsId | The Manual Action of step 9 (SetChargingProfile) | 10. No charging profile id of its own | Missing in EVtivity |
| TC_K_121 | Dynamic charging profiles from CSMS - Pull | PullDynamicScheduleUpdateResponse | 11. No Dynamic charging profiles | Missing in EVtivity |
| TC_Q_109 | Central V2X control with dynamic CSMS setpoint - push | The Manual Action (update-dynamic-schedule) | 11. No Dynamic charging profiles | Missing in EVtivity |
| TC_Q_110 | Central V2X control with dynamic CSMS setpoint - pull | PullDynamicScheduleUpdateResponse | 11. No Dynamic charging profiles | Missing in EVtivity |
| TC_Q_117 | Frequency Support - Central V2X control - push | The Manual Action (update-dynamic-schedule) | 11. No Dynamic charging profiles | Missing in EVtivity |
| TC_Q_103 | V2X Authorisation - ISO15118-20 - Charging needs rejected | NotifyEVChargingNeedsResponse | 12. Never Rejected for an energy transfer mode | Missing in EVtivity |
| TC_Q_107 | V2X Authorisation - ISO15118-20 - Charging only (V2X control) before starting V2X | The Manual Action (NotifyAllowedEnergyTransfer) | 13. No NotifyAllowedEnergyTransfer | Missing in EVtivity |
| TC_K_126 | ISO 15118-20 Dynamic Control Mode - Sets no charging profile | NotifyEVChargingNeedsResponse | 14. A setting takes up to a minute | Missing in EVtivity |
| TC_B_58 | WebSocket Subprotocol validation | Step 2, the answer to the HTTP upgrade | 15. HTTP 400 for a subprotocol it does not support | EVtivity bug |
| TC_N_18 | Clear Monitoring - Too many elements | The ClearVariableMonitoringRequests | 16. One ClearVariableMonitoringRequest, whatever the station's limit | EVtivity bug |
| TC_C_108 | Integrated Payment Terminal - VAT number validation | VatNumberValidationResponse | 17. VAT number validation | EVtivity bug |
| TC_K_113 | Renegotiating a Charging Schedule ISO 15118-20 - Initiated by CSMS | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_K_115 | ISO 15118-20 Dynamic Control Mode - Success | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_K_117 | ISO 15118-20 Dynamic Control Mode - Adjusting charging schedule | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_K_53 | Charging with load leveling based on High Level Communication - Success | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_K_55 | Charging with load leveling based on High Level Communication - EV charging profile exceeds limits | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_K_57 | Renegotiating a Charging Schedule ISO 15118-20 - Initiated by EV | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_K_58 | Renegotiating a Charging Schedule ISO 15118-2 - Initiated by CSMS | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_K_59 | Renegotiating a Charging Schedule ISO 15118-2 - Initiated by CSMS - Send NotifyEVChargingNeeds | NotifyEVChargingNeedsResponse | 18. Charging needs answered before it has recorded the transaction | EVtivity bug |
| TC_M_28 | Certificate Update EV - Success | Step 2, Get15118EVCertificateResponse | 19. Updates only contracts of its own CA | Setup |
| TC_N_103 | Retrieve Log Information - Authentication - HTTPS | The upload over HTTPS | 20. A log server with a self-signed certificate | Setup |

## 5. Network profiles only within its security profile upgrade

**Tests:** TC_B_100, TC_B_105.

**What happened:** EVtivity refused the SetNetworkProfileRequest of TC_B_100, which carries the station's identity
and Basic Auth password: "Station passwords are changed with POST /v1/stations/:id/credentials, not with a generic
OCPP command" (HTTP 400). The bridge answered TC_B_105's `set-network-configuration` with 501.

**Why:** EVtivity sends a network profile, with the identity and password (B09, OCPP 2.1), and sets the
NetworkConfiguration variables of a slot (B09.FR.29, B09.FR.30), only as steps of its own security profile upgrade
(`api/src/services/station-security.service.ts`). It has no operation that sets a network profile otherwise, and its
command API refuses any message that carries a station password.

## 6. No TxProfile again after a transaction resumes

**Tests:** TC_B_116, TC_E_117.

**What happened:** the station resumed its transaction after a reset (TC_B_116) and after an interruption (TC_E_117),
with triggerReason TxResumed and without keeping its TxProfile. EVtivity sent no SetChargingProfileRequest ("The CSMS
did not send SetChargingProfileRequest within 30 s").

**Why:** "CSMS SHALL send the SetChargingProfileRequest for chargingProfilePurpose = TxProfile for these transactions
again", when the station does not keep TxProfiles (B13.FR.31, E17.FR.15). EVtivity's OCPP server has no handling of
TxResumed.

## 7. No receipt URL

**Test:** TC_C_118.

**What happened:** EVtivity answered the NotifySettlementRequest without a receiptUrl ("NotifySettlementResponse has
no receiptUrl").

**Why:** "CSMS SHALL respond with NotifySettlementResponse with receiptUrl" when the station has
PaymentCtrlr.ReceiptByCSMS = true (C21.FR.03). EVtivity leaves receiptUrl out on purpose, "until per-operator receipt
generation is implemented and surfaced via a configurable receiptUrlTemplate setting"
(`ocpp/src/handlers/v2_1/notify-settlement.handler.ts`).

## 8. QR codes with a secret and URL of its own

**Test:** TC_C_131. (TC_C_132 and TC_C_133, where the URL is invalid, pass: EVtivity refuses every URL of the test.)

**What happened:** the bridge had EVtivity's driver portal check the QR code URL of the test
(`https://qr.example.com/CP21_SP1/1/<totp>/1`), and EVtivity refused it ("missing_parameter"); no transaction
started.

**Why:** the test case configures the station with a URL template on its base URL and the shared secret
`mysharedsecret` (WebPaymentsCtrlr), and the CSMS checks the one-time password with that secret (C25.FR.07 - 09).
EVtivity sets these variables on a station itself: a URL template that points to its own driver portal, and a new
random secret (`PUT /v1/stations/{id}/web-payments`). An operator can set neither, so EVtivity cannot check the URLs
of the test case.

## 9. No limit for a transaction

**Tests:** TC_E_102, TC_E_109, TC_E_110, TC_E_111.

**What happened:** the bridge answered `set-transaction-limit` with 501.

**Why:** E16 has the CSMS set a limit (maxCost, maxEnergy, maxTime, maxSoC) for an ongoing transaction and send it in
a TransactionEventResponse (E16.FR.02). EVtivity sends a transactionLimit only for a prepaid card's credit and for an
ad hoc payment; it has no operation that sets one for a transaction.

## 10. No charging profile id of its own

**Test:** TC_K_109.

**What happened:** the test asked for a TxDefaultProfile and left its id to the CSMS. EVtivity refused the command:
"body/chargingProfile must have required property 'id'" (HTTP 400).

**Why:** the test checks that the CSMS gives the profile an id above the station's MaxExternalConstraintsId
(K01.FR.81). EVtivity's API takes the id from the operator, and refuses one at or below MaxExternalConstraintsId
(`api/src/routes/ocpp-commands.ts`); it does not choose an id itself.

## 11. No Dynamic charging profiles

**Tests:** TC_K_121, TC_Q_110 (pull), TC_Q_109, TC_Q_117 (push).

**What happened:** EVtivity answered the station's PullDynamicScheduleUpdateRequest with Rejected, and the bridge
answered `update-dynamic-schedule` with 501.

**Why:** with a Dynamic charging profile, the CSMS sends schedule updates at intervals or on the station's request
(K28, Q04). EVtivity's handler rejects every pull ("The CSMS does not manage dynamic charging schedules",
`ocpp/src/handlers/v2_1/pull-dynamic-schedule-update.handler.ts`), and it sends an UpdateDynamicScheduleRequest only
when an operator sends one.

## 12. Never Rejected for an energy transfer mode

**Test:** TC_Q_103.

**What happened:** the EV asked for the energy transfer AC_BPT, which the test does not allow, and EVtivity answered
the NotifyEVChargingNeedsRequest with Accepted.

**Why:** "CSMS SHALL respond with a NotifyEVChargingNeedsResponse with status = Rejected", if it does not accept the
requested energy transfer (Q01.FR.04). EVtivity never answers Rejected, which would make an ISO 15118-20 station stop
the transaction (`ocpp/src/handlers/v2_1/notify-ev-charging-needs.handler.ts`); it has no allowed energy transfer
modes to check.

## 13. No NotifyAllowedEnergyTransfer

**Test:** TC_Q_107.

**What happened:** EVtivity answered the command NotifyAllowedEnergyTransfer with HTTP 404.

**Why:** EVtivity's command API has no route for NotifyAllowedEnergyTransferRequest (Q01): its OCPP 2.1 command routes
cover the other requests of the CSMS.

## 14. A setting takes up to a minute

**Test:** TC_K_126.

**What happened:** the test had EVtivity stop providing charging profiles (`provide-charging-profiles`, EVtivity's
setting `smartCharging.iso15118Enabled`), and EVtivity still answered the NotifyEVChargingNeedsRequest with Accepted.

**Why:** EVtivity's OCPP server keeps a setting it read for a minute (`OCPP_SETTINGS_CACHE_TTL_MS` in
`database/src/lib/ocpp-settings.ts`), and the API cannot clear that cache. A change reaches the OCPP server after up
to a minute, after the test.

## 17. VAT number validation

**Test:** TC_C_108.

**What happened:** EVtivity answered the VatNumberValidationRequest for EVSE 1 without the evseId ("Expected
VatNumberValidationResponse.evseId 1, got None").

**Why:** "If VatNumberValidationRequest received by CSMS contains an evseId: CSMS SHALL use the same evseId in
VatNumberValidationResponse" (C18.FR.10). EVtivity answers only status and vatNumber
(`ocpp/src/handlers/v2_1/vat-number-validation.handler.ts`). It also checks only the format of a VAT number
(two letters and 2 - 13 letters or digits), so it would accept the invalid number of the test, `NL000000000B00`
(C18.FR.09: Accepted "if validated").

## 18. Charging needs answered before it has recorded the transaction

**Tests:** TC_K_53, TC_K_55, TC_K_57, TC_K_58, TC_K_59, TC_K_113, TC_K_115, TC_K_117. In 2.0.1, TC_K_53 - TC_K_59
pass.

**What happened:** EVtivity answered the NotifyEVChargingNeedsRequest with NoChargingProfile, where the tests expect
it to provide a charging profile. TC_K_53, run alone at 02:06:21 (UTC): EVtivity received the TransactionEventRequest
that started the transaction at .530 and the NotifyEVChargingNeedsRequest at .559, 29 ms later, and answered it with
NoChargingProfile.

**Why:** EVtivity answers Accepted only when it finds an active session on the EVSE in its database
(`scheduledChargingTransaction` in `ocpp/src/services/charging-needs.ts`), and it writes the session from the
TransactionEventRequest after it has answered it (an asynchronous projection). A request that follows within
milliseconds finds no session, so the answer depends on the timing of the station.

## 20. A log server with a self-signed certificate

**Test:** TC_N_103.

**What happened:** the upload to EVtivity's log server over HTTPS failed: "certificate verify failed: self-signed
certificate".

**Why:** EVtivity has no log server of its own. The bridge uses the file receiver of its Docker Compose file, which
makes a self-signed certificate at start; the tests trust only the certificates of their CA (TLS_CA_CERT), as a
station trusts the CSMS's. Over HTTP, the same upload passes (TC_N_102).
