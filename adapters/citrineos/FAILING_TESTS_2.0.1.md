# Why OCPP 2.0.1 tests fail against CitrineOS

In the full run of 2026-12-07 (12:07 - 12:20) against CitrineOS v2.1.0, with the tzi-OCTT and the adapter of this
commit, 238 of the 254 OCPP 2.0.1 test results pass and 16 fail. 14 fail on CitrineOS: 4 on features it lacks and 10
on bugs. 2 fail on Hubject's test service, which CitrineOS uses for V2G certificates: its TLS certificate has expired.
None fails on tzi-OCTT or on the setup here. The [README](README.md#result) sums up the three suites.

A reason has the same number in the three reports; this one has the reasons of the 2.0.1 suite. They give
the evidence: the bridge log, the CitrineOS log (`docker logs`; times are local, UTC+2), CitrineOS's source (paths
under `packages/` of citrineos-core v2.1.0), the OCPP 2.0.1 specification (Part 2) and its test cases (Part 6). Most of
it comes from the runs of 2026-12-05 and 2026-12-06, which failed these tests at the same step as the run of
2026-12-07.

| Test | Name | Fails at | Reason | Kind |
|---|---|---|---|---|
| TC_K_02 | Set Charging Profile - TxProfile without ongoing transaction on the specified EVSE | Step 1, SetChargingProfileRequest | 8. No TxProfile for an unknown transaction | Missing in CitrineOS |
| TC_C_52 | Authorization using Contract Certificates 15118 - Online - Central contract certificate validation - Accepted | The OCSP request | 11. V2G roots from Hubject only | Missing in CitrineOS |
| TC_M_28 | Certificate Update EV - Success | Step 2, Get15118EVCertificateResponse | 12. An ISO 15118 update sent as an installation | Missing in CitrineOS |
| TC_C_50 | Authorization using Contract Certificates 15118 - Online - Local contract certificate validation - Accepted | The OCSP request | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_C_51 | Authorization using Contract Certificates 15118 - Online - Local contract certificate validation - Rejected | The OCSP request | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_K_05 | Clear Charging Profile - With chargingProfileId | ReportChargingProfilesRequest, before the ClearChargingProfile | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_52 | EMS Control - Set / Update External Charging Limit (not on a transaction) - ChargingStationExternalConstraints in report | Step 3, ReportChargingProfilesRequest | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_58 | Renegotiating a Charging Schedule - Initiated by CSMS | SetChargingProfileRequest of the renegotiation | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_59 | Renegotiating a Charging Schedule - Initiated by CSMS - Send NotifyEVChargingNeeds | SetChargingProfileRequest of the renegotiation | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_70 | Set Charging Profile - Multiple Profiles | Step 3, the second SetChargingProfileRequest | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_55 | Charging with load leveling based on High Level Communication - EV charging profile exceeds limits | Step 6, NotifyEVChargingScheduleResponse | 19. Accepts an EV schedule over its limits | CitrineOS bug |
| TC_I_01 | Show EV Driver running total cost during charging - costUpdatedRequest | Step 9, after the first meter value | 20. No running cost after a reading without energy | CitrineOS bug |
| TC_O_28 | Set Display Message - Specific transaction - Remove message after EndTime | Step 1, SetDisplayMessageRequest | 21. Adds a startDateTime | CitrineOS bug |
| TC_A_13 | Update Charging Station Certificate by request of CSMS - Success - Combined Certificate | Step 5, CertificateSignedRequest | 26. A combined certificate signed as a Charging Station certificate only | Missing in CitrineOS |
| TC_A_12 | Update Charging Station Certificate by request of CSMS - Success - V2G Certificate | Step 5, the CertificateSignedRequest that CitrineOS did not send | 27. Hubject's test service has an expired certificate | External |
| TC_M_26 | Certificate Installation EV - Success | Step 2, Get15118EVCertificateResponse | 27. Hubject's test service has an expired certificate | External |

## 8. TxProfile without a transaction: CitrineOS does not send it

**Test:** TC_K_02.

**What happened:** CitrineOS refused to send the SetChargingProfileRequest with a TxProfile: "Transaction
a4282334-a2fa-4b7b-a3c4-fff486100d1e not found on station CP201_SP1." (bridge log, 05:26:16; the bridge answered
502).

**Why:** the test case has the CSMS send a TxProfile for a transaction that the station does not have, which the
station rejects (K01.FR.09, K01.FR.33). CitrineOS looks the transaction up in its own records first and sends
nothing when it is not there. The test case applies to a CSMS that can send such a profile.

## 11. Central contract certificate validation: CitrineOS trusts only Hubject's V2G roots

**Test:** TC_C_52. The station sends the contract certificate chain itself, for the CSMS to validate.

**What happened:** CitrineOS looked for the root of the chain and logged "Cannot find root certificate for
certificate" (05:20:05.987), after "Using default Hubject credentials". It answered without asking the mock OCSP
responder.

**Why:** CitrineOS takes the V2G root certificates from its V2G client (`validateCertificateChainPem` in
`ocpp/src/services/certificate/certificate-authority.ts`), and that client is Hubject only. The contract
certificates of the tests come from their own V2G root (`certs/v2g_root_ca.pem`, CSMS_SETUP.md step 5), which
CitrineOS cannot be given. The OCSP request would then meet the problem of section 16.

## 12. ISO 15118 certificate update: CitrineOS sends it to Hubject as an installation

**Test:** TC_M_28 (Update). The station forwards the EV's CertificateUpdateReq in a Get15118EVCertificateRequest with
action Update (M02.FR.01), and the CSMS answers with the exiResponse that it gets from the Certificate Provisioning
Service. TC_M_26, the installation, passes: Hubject decodes the EV's CertificateInstallationReq and answers that it has
no contract for the tests' PCID, which CitrineOS passes on with status Accepted.

**What happened:** CitrineOS posted the update to Hubject's installation endpoint, which refused it: 400, "Certificate
installation request does not match to the specification" (2026-12-05 21:10:52.617; the same in the runs of
2026-12-06). CitrineOS answered Failed.

**Why:** CitrineOS's only CPS is Hubject (`v2gCA`), and it ignores the action: it posts every request to Hubject's
installation endpoint (`getSignedContractData` in `ocpp/src/services/certificate/client/hubject.ts`, which sends it as
`certificateInstallationReq`).

In the run of 2026-12-07 CitrineOS did not get as far as Hubject's answer: Hubject's TLS certificate has expired
(section 27), and CitrineOS answered Failed at the same step.

## 16. OCSP: CitrineOS writes the serial number of the contract certificate as a negative number

**Tests:** TC_C_50 and TC_C_51. The station sends the hash data of its contract certificate chain in an
AuthorizeRequest, with the responder URL of the tests' OCSP responder, for the CSMS to check the certificates' status.

**What happened** (run of 2026-12-06, 21:04): CitrineOS reached the
responder (README, "What the setup adds to CitrineOS") and asked it about the contract certificate. The responder got
the serial number -77D33A807DC366384973C3AFF832BE9E, and the test failed: "OCSP request about a certificate that is not
in the hash data (serial -77D33A807DC366384973C3AFF832BE9E)". CitrineOS answered the Authorize with Invalid.

**Why:** the contract certificate's serial number is 882CC57F823C99C7B68C3C5007CD4162, and the station sends it so in
its hash data, as OCPP has it (the hexadecimal value, without leading zeroes). Its first bit is set, so as a DER
INTEGER it needs a leading zero byte. CitrineOS passes the hexadecimal string to its ASN.1 encoder as it is
(`sbjsn: reqData.serialNumber` in `createOcspRequest`, `ocpp/src/services/certificate/certificate-util.ts`), and the
INTEGER comes out negative: -77D3... is 882C... read as a signed 128-bit number. No responder knows a certificate with
a negative serial (RFC 5280 has positive serial numbers). TC_M_24, where the station sends the OCSP request itself,
passes. The run of 2026-12-07 failed both tests the same way.

## 17. Schedule ids that collide in CitrineOS's database

**Tests:** TC_K_05, TC_K_52, TC_K_58, TC_K_59 and TC_K_70.

**What happened:** after CitrineOS's GetChargingProfilesRequest, the station reported its TxDefaultProfile (id 100, with
schedule id 1) in a ReportChargingProfilesRequest. CitrineOS answered with a CALLERROR InternalError, "Validation error"
(05:26:43.232). Its log has the cause: SequelizeUniqueConstraintError, a unique violation on the id 1. The run of 16:41
went the same way (16:50:38). In that run TC_K_58 and TC_K_59 got to their renegotiation, once their charging needs
carried parameters (tzi-OCTT 1a368a8). CitrineOS refused to send the SetChargingProfileRequest
that the test asked for, a TxProfile with schedule id 1, with HTTP 500 "Validation error" (bridge log, 16:52:13 and
16:52:31; the bridge answered 502).

The run of 2026-12-07 went the same way, and two more tests met the same key. TC_K_52's station reported its
ChargingStationExternalConstraints profile, also with schedule id 1, and CitrineOS answered with the same CALLERROR
(12:16:04). In TC_K_70 CitrineOS sent the first of the two profiles the test asked for, a TxDefaultProfile with schedule
id 1. It refused to send the second, a ChargingStationMaxProfile with another profile id and the same schedule id, with
HTTP 500 "Validation error" (bridge log, 12:16:25).

**Why:** CitrineOS keys the charging schedules it stores by station and schedule id (the unique key
`stationName_tenantId_id` in `dal/src/models/charging-profile/charging-schedule.ts`). It already stored a schedule
with id 1 for `CP201_SP1`, of a profile that it had set in an earlier test, and storing the reported one failed. OCPP
defines the schedule id only as "Identifies the ChargingSchedule" (ChargingScheduleType). Nothing in it forbids a
station to report a profile whose schedule id equals that of another profile, so the report is valid; CitrineOS fails
on its own database.

## 19. EV charging schedule: CitrineOS accepts one over its limits

**Test:** TC_K_55, since its charging needs carry parameters (tzi-OCTT 1a368a8).

**What happened:** in the run of 16:41 the station sent an EV charging schedule over the limits of the profile that
CitrineOS had set. CitrineOS noticed: "EV charging schedule is NOT within limits of existing ChargingSchedule: Error:
Given limits 64 exceeds existing limits 32 in charging profile 29" (16:52:05.737). It answered the
NotifyEVChargingScheduleRequest with Accepted, and the test failed at step 6, which expects Rejected.

**Why:** K15.FR.12: when the "EV charging profile is NOT within limits of CSMS ChargingSchedule", the "CSMS responds
with NotifyEVChargingScheduleResponse with *status* `Rejected` to Charging Station" (K17.FR.12 says the same for a
renegotiation). CitrineOS always answers Accepted. A comment in
`ocpp/src/handlers/requests/2/notify-ev-charging-schedule-request-ocpp-2-handler.ts` names the description of the
status field as its reason. The 2.1 TC_K_55 fails the same way ([FAILING_TESTS_2.1.md](FAILING_TESTS_2.1.md), 19).

## 20. Running cost: nothing after a reading without energy

**Test:** TC_I_01.

**What happened:** CitrineOS's TransactionEventResponse to the first periodic meter value had no totalCost, and no
CostUpdatedRequest followed within 15 s (05:25:07 - 05:25:26). CitrineOS sent no CostUpdatedRequest in the whole
run.

**Why:** with `sendCostUpdatedOnMeterValue`, which `docker-compose.override.yml` sets for this test, CitrineOS returns
the running cost in the TransactionEventResponse to an Updated event. It does that only once the transaction has
energy (`transaction.totalKwh` in `ocpp/src/handlers/requests/2/transaction-event-request-ocpp-2-handler.ts`), and it
sends no CostUpdatedRequest in this mode. It computes the energy as the difference between the first and the last
register reading (`MeterValueUtils.getTotalKwh` in `base/src/util/meter-value-utils.ts`), so the first reading gives
none, and the first response has no cost.

The test case: "The CSMS sends a CostUpdatedRequest ... This step will be executed after every
TransactionEventResponse, if the message did not contain a totalCost" (TC_I_01_CSMS), after I02.FR.01: "The CSMS
SHALL send either a CostUpdatedRequest at a relevant interval/moment or return the running cost in a
TransactionEventResponse." CitrineOS's other mode, `costUpdatedInterval`, sends CostUpdatedRequests on a timer; it
takes exactly one of the two.

## 21. Display message: CitrineOS adds a startDateTime

**Test:** TC_O_28.

**What happened:** the trigger asked for a SetDisplayMessageRequest with an endDateTime and no startDateTime.
CitrineOS's request carried startDateTime 2026-12-05T03:34:09.637Z (05:34:09).

**Why:** CitrineOS's SetDisplayMessage endpoint sets startDateTime to the current time when it is missing
(`ocpp/src/apis/ocpp/2/configuration/set-display-message-endpoint.ts`, line 58). The test case validates "message.
startDateTime is <omitted>" (TC_O_28_CSMS). An omitted startDateTime means "directly" (MessageInfoType: "If omitted:
directly"), so the meaning is close, but the request is not the one asked for.

## 24. Clearing monitors: CitrineOS acts before it stores the station's limit

**Tests:** TC_N_18, and TC_B_08 (Get Variables - limit to maximum number of values) on the same cause. Both passed in
the run of 2026-12-07.

**What happened:** the test had CitrineOS read `MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring]`, which the
station gave as 3 (05:32:06), and then clear 4 monitors. CitrineOS sent the 4 ids in one
ClearVariableMonitoringRequest.

**Why:** N06.FR.04: "The CSMS SHALL NOT put more *id* elements in a ClearVariableMonitoringRequest than reported by the
Charging Station via: `ItemsPerMessageClearVariableMonitoring` and `BytesPerMessageClearVariableMonitoring`." CitrineOS
answers a trigger with the station's answer before it stores what the answer says (README, "Known limitations"). The
clear request, the same second, found no limit yet. The test passes at times.

TC_N_18 passed in the runs of 2026-12-06 and 2026-12-07: CitrineOS does not always lose the race. TC_B_08 has CitrineOS
read `DeviceDataCtrlr.ItemsPerMessage[GetVariables]` (its Configuration State: "Configure (using getVariablesRequest)")
and then ask for 5 variables. In an earlier run of 2026-12-07 CitrineOS sent the read at 10:31:48.230, got the
station's 4 at .260, and called the trigger back at .261, but its handler only began to store the value at .263; the
next request, at .272, found no limit, and CitrineOS asked for the 5 variables in one GetVariablesRequest (B06.FR.05:
"The CSMS SHALL NOT send more GetVariableData elements in a GetVariablesRequest than reported by the Charging Station
via ItemsPerMessageGetVariables"). In the 2.1 suite, TC_B_08 fails on the same cause.

## 26. Combined certificate: CitrineOS signs it as a Charging Station certificate only

**Test:** TC_A_13. Part 6 has no TC_A_13_CSMS; tzi-OCTT describes this test from the specification. The CSMS triggers
SignCombinedCertificate, and the station sends a SignCertificateRequest without certificateType: "When omitted the
certificate is to be used for both the 15118 connection (if implemented) and the Charging Station to CSMS connection"
(SignCertificateRequest).

**What happened:** CitrineOS signed the CSR with its CSMS CA, the tests' `certs/ca.pem` (O=TZI Test, CN=Test CSMS Root
CA), and the test failed at step 5: "The certificate chain is not signed by the configured root certificate (CN=V2G
Root CA QA G1, DC=V2G, O=Hubject GmbH, C=DE)" (trigger at 12:07:59).

**Why:** CitrineOS treats a CSR without certificateType as one for a Charging Station certificate
(`certificateType ?? CertificateSigningUseEnum.ChargingStationCertificate` in
`ocpp/src/handlers/requests/2/sign-certificate-request-ocpp-2-handler.ts`). The certificate is then outside the V2G
hierarchy and cannot serve the ISO 15118 connection. Step 5 applies the tool validation of the official TC_A_12 to the
certificate's V2G side: "signed by the V2G Root or SubCA certificate from the configured V2G certificate chain".

## 27. Hubject's test service: its TLS certificate has expired

**Tests:** TC_A_12 and TC_M_26, and TC_M_28 (section 12). This is not a failure of CitrineOS, nor of tzi-OCTT or the
setup here.

**What happened:** CitrineOS has V2G certificates signed, and gets contract data, through Hubject's test service
(`open.plugncharge-test.hubject.com`). Its TLS server certificate (CN plugncharge-qa.hubject.com) expired on 2026-12-06
at 23:59:59 UTC, and CitrineOS's calls fail with "certificate has expired" (11 times in its log of the runs of
2026-12-07). In TC_A_12 CitrineOS sent no CertificateSignedRequest, and the test timed out at step 5; in TC_M_26 it
answered the Get15118EVCertificateRequest with Failed. Both tests passed in the run of 2026-12-06.

**Why:** CitrineOS's V2G certificate authority and CPS can only be Hubject (README, "Hubject's V2G root"). The tests
pass again once Hubject renews its certificate.
