# Why OCPP 2.1 tests fail against CitrineOS

In the full run of 2026-12-07 (12:31 - 12:55) against CitrineOS v2.1.0, with the tzi-OCTT and the adapter of this
commit, 261 of the 333 OCPP 2.1 test results pass, 1 is skipped (TC_Q_102, which the errata of 2026-09 removed) and 71
fail. 69 fail on CitrineOS: 30 on features it lacks over OCPP 2.1, and 39 on bugs. 17 of the bugs are one: its OCPP
2.1 endpoints accept only the values of OCPP 2.0.1 (reason 15). 2 fail on Hubject's test service, which CitrineOS uses
for V2G certificates: its TLS certificate has expired (reason 27). None fails on tzi-OCTT or on the setup here. The
[README](README.md#result) sums up the three suites.

A reason has the same number in the three reports; this one has the reasons of the 2.1 suite. Many are those
of the 2.0.1 suite, explained in [FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md) under the same number. They give the
evidence: the bridge log, the CitrineOS log (`docker logs`; times are local, UTC+2), CitrineOS's source (paths under
`packages/` of citrineos-core v2.1.0), the OCPP 2.1 specification (Part 2) and its test cases (Part 6). Most of it
comes from the run of 2026-12-05 (05:47 - 06:09), which failed these tests at the same step as the runs of 2026-12-06
and 2026-12-07.

| Test | Name | Fails at | Reason | Kind |
|---|---|---|---|---|
| TC_A_19 | Upgrade Charging Station Security Profile - Accepted | Its first trigger, set-security-profile | 5. No record of a station's security profile | Missing in CitrineOS |
| TC_B_105 | Set new NetworkConnectionProfile - Add new NetworkConfiguration using SetVariables | The trigger set-network-configuration | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_C_125 | Ad hoc payment via stand-alone payment terminal - central cost calculation | The trigger kiosk-payment-authorized | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_C_126 | Ad hoc payment via stand-alone payment terminal - local cost calculation | The trigger kiosk-payment-authorized | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_E_102 | Transactions with fixed cost, energy or time - CSMS and CS both specify limits | The trigger set-transaction-limit | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_E_109 | Transactions with fixed cost, energy or time - CSMS calculates costs and specifies cost limit | The trigger set-transaction-limit | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_E_110 | Transactions with fixed cost, energy or time - CSMS specifies energy limit | The trigger set-transaction-limit | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_E_111 | Transactions with fixed cost, energy or time - CSMS specifies time limit | The trigger set-transaction-limit | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_I_106 | Set Default Tariff - validations | GetTariffsRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_I_110 | Clear Tariffs - DefaultTariff | ClearTariffsRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_I_113 | Local Cost Calculation - Change transaction tariff - TariffMaxElements | ChangeTransactionTariffRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_I_114 | Local Cost Calculation - Change transaction tariff - TariffConditionsSupported is false | ChangeTransactionTariffRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_I_115 | Local Cost Calculation - Change transaction tariff - TariffConditionsSupported is true | ChangeTransactionTariffRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_K_118 | Priority Charging - Requesting priority charging remotely | UsePriorityChargingRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_K_126 | ISO 15118-20 Dynamic Control Mode - Sets no charging profile | The trigger provide-charging-profiles | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_N_102 | Retrieve Log Information - Authentication - HTTP | The trigger get-log | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_N_103 | Retrieve Log Information - Authentication - HTTPS | The trigger get-log | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_N_107 | Set Variable Monitoring - Get Periodic Event Streams - Goodflow | GetPeriodicEventStreamRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_R_107 | Configure DER control settings at CS | ClearDERControlRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_S_102 | Battery Swap - Remote Start - not enough batteries | RequestBatterySwapRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_S_103 | Battery Swap - Remote Start - enough batteries available | RequestBatterySwapRequest | 6. OCPP 2.1 operations it does not have | Missing in CitrineOS |
| TC_N_105 | Set Variable Monitoring - Set Frequent Periodic Variable Monitoring - Periodic | OpenPeriodicEventStreamRequest | 7. OCPP 2.1 messages it does not know | Missing in CitrineOS |
| TC_R_108 | Charging station reporting a DER event | NotifyDERAlarmRequest | 7. OCPP 2.1 messages it does not know | Missing in CitrineOS |
| TC_K_02 | Set Charging Profile - TxProfile without ongoing transaction on the specified EVSE | SetChargingProfileRequest | 8. No TxProfile for an unknown transaction | Missing in CitrineOS |
| TC_E_117 | Set Charging Profile - Resuming transaction after interruption - TxResumptionTimeout not expired - TxAllowEnergyTransferResumption is true | SetChargingProfileRequest after the resumption | 9. No TxProfile again after a resumed transaction | Missing in CitrineOS |
| TC_K_109 | EMS Control - Set Charging Profile - MaxExternalConstraintsId | SetChargingProfileRequest with an id the CSMS chooses | 10. Does not choose a profile id | Missing in CitrineOS |
| TC_C_52 | Authorization using Contract Certificates 15118 - Online - Central contract certificate validation - Accepted | The OCSP request | 11. V2G roots from Hubject only | Missing in CitrineOS |
| TC_M_28 | Certificate Update EV - Success | Get15118EVCertificateResponse | 12. An ISO 15118 update sent as an installation | Missing in CitrineOS |
| TC_M_100 | Certificate Installation EV - ISO 15118-20 - Success | Get15118EVCertificateResponse | 13. No remainingContracts (M01.FR.04) | Missing in CitrineOS |
| TC_C_118 | Settlement at end of transaction - settled by CS, receipt by CSMS | NotifySettlementResponse.receiptUrl | 14. No receipt service | Missing in CitrineOS |
| TC_A_112 | Update Charging Station Certificate by request of CSMS - Success - V2G Certificate -20 | TriggerMessageRequest (SignV2G20Certificate) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_B_100 | Set new NetworkConnectionProfile - Identity and password | SetNetworkProfileRequest (ocppVersion OCPP21) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_B_103 | Reset ImmediateAndResume - With Ongoing Transaction - Resuming Energy Transfer | ResetRequest (ImmediateAndResume) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_B_104 | Reset ImmediateAndResume - Without ongoing transaction | ResetRequest (ImmediateAndResume) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_B_116 | Reset ImmediateAndResume - With Ongoing Transaction and SmartCharging - resuming energytransfer | ResetRequest (ImmediateAndResume) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_F_100 | Trigger message - CustomTrigger | TriggerMessageRequest (CustomTrigger) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_K_104 | Set Charging Profile - PriorityCharging | SetChargingProfileRequest (PriorityCharging) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_K_121 | Dynamic charging profiles from CSMS - Pull | SetChargingProfileRequest (Dynamic) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_M_101 | Install CA certificate - OEMRootCertificate | InstallCertificateRequest (OEMRootCertificate) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_N_100 | Retrieve Log Information - DataCollectorLog - Success | GetLogRequest (DataCollectorLog) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_Q_109 | Central V2X control with dynamic CSMS setpoint - push | SetChargingProfileRequest (Dynamic) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_Q_110 | Central V2X control with dynamic CSMS setpoint - pull | SetChargingProfileRequest (Dynamic) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_Q_111 | External V2X control - with a charging profile from CSMS - setpoint | SetChargingProfileRequest (period without limit) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_Q_112 | External V2X control - with a charging profile from CSMS - limit | SetChargingProfileRequest (Dynamic) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_Q_117 | Frequency Support - Central V2X control - push | SetChargingProfileRequest (Dynamic) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_Q_120 | Frequency Support - Local V2X control - AFRR support | SetChargingProfileRequest (period without limit) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_Q_124 | Local V2X control for load balancing - good flow | SetChargingProfileRequest (period without limit) | 15. OCPP 2.0.1 values only | CitrineOS bug |
| TC_C_50 | Authorization using Contract Certificates 15118 - Online - Local contract certificate validation - Accepted | The OCSP request | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_C_51 | Authorization using Contract Certificates 15118 - Online - Local contract certificate validation - Rejected | The OCSP request | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_K_101 | Set Charging Profile - Change operation mode | AuthorizeResponse | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_Q_103 | V2X Authorisation - ISO15118-20 - Charging needs rejected | AuthorizeResponse | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_Q_107 | V2X Authorisation - ISO15118-20 - Charging only (V2X control) before starting V2X | AuthorizeResponse | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_Q_108 | V2X Authorisation - ISO15118-20 - Central V2X control with charging schedule | AuthorizeResponse | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_Q_121 | Frequency Support - Local V2X control | AuthorizeResponse | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_Q_125 | Idle operationMode - Idle, minimizing energy consumption - Idle with EvseSleep | AuthorizeResponse | 16. OCSP request with a negative serial number | CitrineOS bug |
| TC_K_05 | Clear Charging Profile - With chargingProfileId | ReportChargingProfilesRequest | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_58 | Renegotiating a Charging Schedule ISO 15118-2 - Initiated by CSMS | SetChargingProfileRequest | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_59 | Renegotiating a Charging Schedule ISO 15118-2 - Initiated by CSMS - Send NotifyEVChargingNeeds | SetChargingProfileRequest | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_70 | Set Charging Profile - Multiple Profiles | The second SetChargingProfileRequest | 17. Schedule ids that collide in its database | CitrineOS bug |
| TC_K_113 | Renegotiating a Charging Schedule ISO 15118-20 - Initiated by CSMS | NotifyEVChargingNeedsResponse | 18. Ignores the ISO 15118-20 parameters | CitrineOS bug |
| TC_K_114 | Renegotiating a Charging Schedule ISO 15118-20 - Initiated by EV | NotifyEVChargingNeedsResponse | 18. Ignores the ISO 15118-20 parameters | CitrineOS bug |
| TC_K_115 | ISO 15118-20 Dynamic Control Mode - Success | NotifyEVChargingNeedsResponse | 18. Ignores the ISO 15118-20 parameters | CitrineOS bug |
| TC_K_117 | ISO 15118-20 Dynamic Control Mode - Adjusting charging schedule | NotifyEVChargingNeedsResponse | 18. Ignores the ISO 15118-20 parameters | CitrineOS bug |
| TC_K_55 | Charging with load leveling based on High Level Communication - EV charging profile exceeds limits | NotifyEVChargingScheduleResponse | 19. Accepts an EV schedule over its limits | CitrineOS bug |
| TC_I_01 | Show EV Driver running total cost during charging - costUpdatedRequest | CostUpdatedRequest after the first meter value | 20. No running cost after a reading without energy | CitrineOS bug |
| TC_O_28 | Set Display Message - Specific transaction - Remove message after EndTime | SetDisplayMessageRequest | 21. Adds a startDateTime | CitrineOS bug |
| TC_C_131 | Ad hoc payment via static or dynamic QR code - success | RequestStartTransactionRequest | 23. No schema for NotifyWebPaymentStarted | CitrineOS bug |
| TC_B_08 | Get Variables - limit to maximum number of values | The number of GetVariablesRequests | 24. Acts before it stores the station's limit | CitrineOS bug |
| TC_A_12 | Update Charging Station Certificate by request of CSMS - Success - V2G Certificate | The CertificateSignedRequest that CitrineOS did not send | 27. Hubject's test service has an expired certificate | External |
| TC_M_26 | Certificate Installation EV - Success | Get15118EVCertificateResponse | 27. Hubject's test service has an expired certificate | External |
| TC_E_108 | Transactions with fixed cost, energy or time - CS calculates costs and specifies limit | TransactionEventResponse.transactionLimit | 25. Echoes the station's own limit | CitrineOS bug |

## 5. Security profile upgrade: CitrineOS keeps no record of a station's security profile

**Test:** TC_A_19. The trigger `set-security-profile` was answered 501, as in the 2.0.1 suite
([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 5), at 05:48:41.

## 6. OCPP 2.1 operations that CitrineOS does not have

**Tests:** 20. The bridge answered the trigger 501, with the reason:

| Operation | The bridge's reason | Tests |
|---|---|---|
| Set a network configuration through the device model (B09) | "CitrineOS has no operation that sets a network configuration through the device model (B09)" | TC_B_105 |
| A payment kiosk (C24) | "CitrineOS has no interface for a payment kiosk (C24)" | TC_C_125, TC_C_126 |
| A limit for the ongoing or next transaction (E16) | "CitrineOS has no operation that configures a limit for the ongoing or next transaction (E16)" | TC_E_102, TC_E_109, TC_E_110, TC_E_111 |
| GetTariffs, ClearTariffs, ChangeTransactionTariff | "CitrineOS has no endpoint that sends ... over OCPP 2.1" | TC_I_106 (GetTariffs), TC_I_110 (ClearTariffs), TC_I_113, TC_I_114, TC_I_115 (ChangeTransactionTariff) |
| UsePriorityCharging | "CitrineOS has no endpoint that sends UsePriorityCharging over OCPP 2.1" | TC_K_118 |
| Answering charging needs with NoChargingProfile (K18, K19) | "CitrineOS has no setting to answer NotifyEVChargingNeeds with NoChargingProfile (K18, K19)" | TC_K_126 |
| A log server for the station to upload to | "CitrineOS has no log server of its own, so it cannot give a remoteLocation for the station to upload to" | TC_N_102, TC_N_103 |
| GetPeriodicEventStream | "CitrineOS has no endpoint that sends GetPeriodicEventStream over OCPP 2.1" | TC_N_107 |
| ClearDERControl | "CitrineOS has no endpoint that sends ClearDERControl over OCPP 2.1" | TC_R_107 |
| RequestBatterySwap | "CitrineOS has no endpoint that sends RequestBatterySwap over OCPP 2.1" | TC_S_102, TC_S_103 |


## 7. OCPP 2.1 messages from the station that CitrineOS does not know

**Tests:** TC_N_105 and TC_R_108. CitrineOS validates every message against its schema record
(`OCPP2_1_CALL_SCHEMA_RECORD` in `base/src/interfaces/schema/mapping-schema.ts`), and two messages of the station are
not in it: **OpenPeriodicEventStream** (TC_N_105) and **NotifyDERAlarm** (TC_R_108). CitrineOS logged "No schema found
for action ..." (06:05:33.480, 06:09:05.861) and answered with a CALLERROR FormatViolation. These are parts of OCPP
2.1 that CitrineOS does not support: periodic event streams and DER control.

## 8. TxProfile without a transaction: CitrineOS does not send it

**Test:** TC_K_02, as in the 2.0.1 suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 8): "Transaction
0040d95a-df33-41d7-b756-0828eed08e11 not found on station CP21_SP1." (bridge log, 06:00:31).

## 9. Resumed transactions: CitrineOS does not send the TxProfile again

**Test:** TC_E_117.

**What happened:** after the station restored its connection and resumed the transaction, the test waited 15 s for
the SetChargingProfileRequest with the TxProfile, which did not come (05:55:16 - 05:55:38).

**Why:** E17.FR.15: "CSMS SHALL send the SetChargingProfileRequest for chargingProfilePurpose = TxProfile for these
transactions again", when a station reports resumed transactions and does not keep charging profiles across a
restart. CitrineOS does not.

## 10. Profile ids: CitrineOS does not choose one

**Test:** TC_K_109.

**What happened:** the test asked for a TxDefaultProfile without an id, for the CSMS to choose one above
MaxExternalConstraintsId (10). CitrineOS refused: "body/chargingProfile must have required property 'id'" (bridge
log, 06:01:03).

**Why:** K01.FR.80 has the CSMS choose the ids of its charging profiles above `SmartChargingCtrlr.
MaxExternalConstraintsId`, and the test case's Manual Action is "Request the CSMS to send a TxDefaultProfile Charging
Profile". CitrineOS's SetChargingProfile endpoint takes the request as OCPP has it, with the id set by the caller,
and does not choose one.

## 11. Central contract certificate validation: CitrineOS trusts only Hubject's V2G roots

**Test:** TC_C_52. CitrineOS did not find the root of the contract certificate among Hubject's: "Cannot find root
certificate for certificate" (2026-12-05 05:52:03.694), as in the 2.0.1 suite
([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 11).

## 12. ISO 15118 certificate update: CitrineOS sends it to Hubject as an installation

**Test:** TC_M_28. CitrineOS posts the EV's CertificateUpdateReq to Hubject's installation endpoint, which refuses it
("Certificate installation request does not match to the specification", 2026-12-05 21:10:58.747), as in the 2.0.1
suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 12). TC_M_26, the installation, passes.

## 13. ISO 15118-20 certificate installation: CitrineOS returns no remainingContracts

**Test:** TC_M_100, the ISO 15118-20 variant of TC_M_26. The station sends the EV's ISO 15118-20
CertificateInstallationReq with maximumContractCertificateChains 10, and the test case expects three contract
certificate chains, one per request, with remainingContracts 2, 1 and 0 (M01.FR.04, M01.FR.07).

**What happened** (2026-12-06 04:20:25.524, the same in the later runs of that day): Hubject decoded the request and
answered WARNING_NoContractMatchingPCIDFound in an ISO 15118-20 CertificateInstallationRes with the EV's session ID.
CitrineOS passed it on with status Accepted but without remainingContracts, and the test failed: "Expected
Get15118EVCertificateResponse.remainingContracts 2, got None".

**Why:** CitrineOS has remainingContracts only in its message type
(`types/src/ocpp/model/2.1/types/Get15118EVCertificateResponse.ts`): nothing reads maximumContractCertificateChains or
counts the contracts (M01.FR.04). And Hubject has no contract for the tests' EV, let alone the three that the test
case expects.

## 14. Receipts: CitrineOS has no receipt service

**Test:** TC_C_118. The station sends a NotifySettlementRequest without a receiptUrl, and the CSMS answers with one
(C21.FR.03): "receiptUrl must be <not omitted>", and the test case's post scenario validation, "Verify that the receipt
URL provided by the CSMS is valid and accessible."

**What happened** (2026-12-06): CitrineOS logged "ReceiptByCSMS is true but no receiptBaseUrl configured in
transactions module config. Cannot generate receiptUrl." and answered without one.

**Why:** CitrineOS gives a receiptUrl when the station's `PaymentCtrlr.ReceiptByCSMS` is true (`provision.py` stores
it), built from its setting `transactions.receiptBaseUrl` and the receipt reference
(`notify-settlement-request-ocpp-21-handler.ts`). That setting is the address of a receipt service of the operator:
CitrineOS serves no receipts itself, and this setup has no such service. With the setting, the test fails on the URL
leading nowhere instead.

## 15. CitrineOS's OCPP 2.1 endpoints accept only the values of OCPP 2.0.1

**Tests:** 17. In each, the bridge forwarded a request with a value that OCPP 2.1 added, and CitrineOS's REST API
refused it with HTTP 400 (`FST_ERR_VALIDATION`); the bridge answered 502:

| Request | Value new in OCPP 2.1 | CitrineOS's message | Tests |
|---|---|---|---|
| TriggerMessage | requestedMessage SignV2G20Certificate, CustomTrigger | body/requestedMessage must be equal to one of the allowed values | TC_A_112, TC_F_100 |
| SetNetworkProfile | connectionData.ocppVersion OCPP21 | body/connectionData/ocppVersion must be equal to one of the allowed values | TC_B_100 |
| Reset | type ImmediateAndResume | body/type must be equal to one of the allowed values | TC_B_103, TC_B_104, TC_B_116 |
| SetChargingProfile | chargingProfilePurpose PriorityCharging | body/chargingProfile/chargingProfilePurpose must be equal to one of the allowed values | TC_K_104 |
| SetChargingProfile | chargingProfileKind Dynamic | body/chargingProfile/chargingProfileKind must be equal to one of the allowed values | TC_K_121, TC_Q_109, TC_Q_110, TC_Q_112, TC_Q_117 |
| SetChargingProfile | a chargingSchedulePeriod without limit | body/chargingProfile/chargingSchedule/0/chargingSchedulePeriod/0 must have required property 'limit' | TC_Q_111, TC_Q_120, TC_Q_124 |
| InstallCertificate | certificateType OEMRootCertificate | body/certificateType must be equal to one of the allowed values | TC_M_101 |
| GetLog | logType DataCollectorLog | body/logType must be equal to one of the allowed values | TC_N_100 |

Each of these values is marked "(2.1)" in OCPP 2.1's enumerations (Part 2), and a chargingSchedulePeriod's limit is
"Optional only when not required by the operationMode, as in CentralSetpoint, ExternalSetpoint, ExternalLimits,
LocalFrequency, LocalLoadBalancing" (ChargingSchedulePeriodType). CitrineOS's `/ocpp/2.1/...` endpoints validate the
request against schemas with the enumerations and required fields of OCPP 2.0.1.

## 16. OCSP: CitrineOS writes the serial number of the contract certificate as a negative number

**Tests:** TC_C_50 and TC_C_51, as in the 2.0.1 suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 16); and
TC_K_101, TC_Q_103, TC_Q_107, TC_Q_108, TC_Q_121 and TC_Q_125, which start an ISO 15118-20 transaction with the
contract certificate (the reusable state `iso15118_20_transaction_just_started`, which starts the tests' OCSP responder
on port 19080).

**What happened** (run of 2026-12-06): CitrineOS reached the responder and asked it about the contract certificate
with the serial number -77D33A807DC366384973C3AFF832BE9E. In TC_C_50 and TC_C_51 the test failed on that request, as
in 2.0.1. In the other six, the responder could not sign an answer about a negative serial ("ValueError: Negative
integers are not supported") and closed the connection, CitrineOS logged "Failed to fetch OCSP response: TypeError:
fetch failed", and answered the Authorize with Invalid: "Expected AuthorizeResponse.idTokenInfo.status Accepted, got
Invalid".

**Why:** CitrineOS passes the hexadecimal serial of the hash data to its ASN.1 encoder as it is (`sbjsn:
reqData.serialNumber` in `createOcspRequest`, `ocpp/src/services/certificate/certificate-util.ts`), without the
leading zero byte that the serial 882CC57F823C99C7B68C3C5007CD4162 needs, so the INTEGER comes out negative. TC_M_24,
where the station sends the OCSP request itself, passes.

## 17. Schedule ids that collide in CitrineOS's database

**Tests:** TC_K_05, TC_K_58, TC_K_59 and TC_K_70.

**What happened:**
- TC_K_05: as in the 2.0.1 suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 17), CitrineOS answered
  the station's ReportChargingProfilesRequest with a CALLERROR InternalError, "Validation error" (06:00:40.277).
- TC_K_58 and TC_K_59: CitrineOS refused to send the SetChargingProfileRequest that the test asked for, with HTTP
  500, "Validation error" (bridge log, 06:02:34 and 06:02:38). It had just sent a profile of its own after the
  station's NotifyEVChargingNeedsRequest (profile 5016, schedule 10), and the test's profile replaces that one with
  schedule id 1.
- TC_K_70: the same answer for the second profile of the test, a ChargingStationMaxProfile with schedule id 1, just
  after a TxDefaultProfile with schedule id 1 (06:02:44).

**Why:** CitrineOS keys stored charging schedules by station and schedule id
(`dal/src/models/charging-profile/charging-schedule.ts`), and "Validation error" is the message of the database's
unique violation. Each failing request has a schedule id that another stored profile of the station already uses.
OCPP 2.1 has the schedule id as required, without a rule that it differ between the profiles of a station
(ChargingScheduleType).

## 18. EV charging needs

**Tests:** TC_K_113, TC_K_114, TC_K_115 and TC_K_117. CitrineOS answered each NotifyEVChargingNeedsRequest with
Rejected (06:01:09 - 06:01:18), after "Matched chargingParameters and requestedEnergyTransfer type: false".

OCPP 2.1 K17.FR.06: "A NotifyEVChargingNeedsRequest SHALL contain either *ACChargingParameters* or
*DCChargingParameters* when Charging Station is using ISO 15118-2, or *V2XChargingParameters* when using ISO
15118-20." All four send `v2xChargingParameters`, as an ISO 15118-20 station does. TC_K_113's, at 06:01:09:
requestedEnergyTransfer AC_single_phase, controlMode ScheduledControl, and `v2xChargingParameters` with maxChargePower
and maxDischargePower 10000. CitrineOS matches only `acChargingParameters` and `dcChargingParameters` against the
requested energy transfer (`ocpp/src/handlers/requests/2/notify-ev-charging-needs-request-ocpp-2-handler.ts`), so it
rejects every ISO 15118-20 request: a CitrineOS bug.

## 19. EV charging schedule: CitrineOS accepts one over its limits

**Test:** TC_K_55.

**What happened:** the EV's charging schedule exceeded the CSMS's limits. CitrineOS noticed, "EV charging schedule
is NOT within limits of existing ChargingSchedule: Error: Given limits 1064 exceeds existing limits 32 in charging
profile 23" (06:02:28.080), and answered the NotifyEVChargingScheduleRequest with Accepted.

**Why:** K17.FR.12 (2.1): when the EV charging profile "is NOT within limits of CSMS ChargingSchedule", the "CSMS
responds with NotifyEVChargingScheduleResponse with *status* `Rejected`". CitrineOS always answers Accepted; a
comment in `ocpp/src/handlers/requests/2/notify-ev-charging-schedule-request-ocpp-2-handler.ts` names the
description of the status field as its reason ("It does not imply any approval of the charging schedule").

## 20. Running cost: nothing after a reading without energy

**Test:** TC_I_01, as in the 2.0.1 suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 20): no totalCost
in the response to the first meter value, and no CostUpdatedRequest within 15 s (05:58:50 - 05:59:10).

## 21. Display message: CitrineOS adds a startDateTime

**Test:** TC_O_28, as in the 2.0.1 suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 21): the request
carried startDateTime 2026-12-05T04:08:02.372Z (06:08:02).

## 23. QR code payments: CitrineOS has no schema for NotifyWebPaymentStarted

**Test:** TC_C_131. CitrineOS sends NotifyWebPaymentStarted itself in a QR code payment, and the message is not in its
schema record (`OCPP2_1_CALL_SCHEMA_RECORD` in `base/src/interfaces/schema/mapping-schema.ts`). It validated the
one-time password, then logged "No schema found for action NotifyWebPaymentStarted" and "NotifyWebPaymentStarted to
station CP21_SP1 failed (non-fatal)" (05:51:00.031), and sent no RequestStartTransactionRequest. CitrineOS has the
flow (`InitiateWebPaymentEndpoint`) but not the schema of its first message, as with the 1.6 SignedUpdateFirmware
([FAILING_TESTS_1.6.md](FAILING_TESTS_1.6.md), 22).

## 24. Reading variables: CitrineOS acts before it stores the station's limit

**Test:** TC_B_08. The test had CitrineOS read `DeviceDataCtrlr.ItemsPerMessage[GetVariables]`, which the station
gave as 4 (05:49:09), and then ask for 5 variables; CitrineOS sent them in one GetVariablesRequest (05:49:10). The
cause is that of TC_N_18 in the 2.0.1 suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), 24). The
2.0.1 TC_B_08 passed in its run.

## 25. Transaction limit: CitrineOS echoes the station's own limit

**Test:** TC_E_108. The station calculates the cost and reports a limit.

**What happened:** the station sent a TransactionEventRequest Updated with triggerReason LimitSet and
`transactionLimit.maxCost` 2.00. CitrineOS's TransactionEventResponse carried `transactionLimit` with maxCost 2
(05:54:54 - 05:54:58). The test case validates the response: "transactionLimit must be <omitted>".

**Why:** CitrineOS adds the limit that it has stored for the transaction to a response when it differs from the
limit in the station's event (`syncTransactionLimitToResponse` in
`ocpp/src/handlers/requests/2/transaction-event-request-ocpp-2-handler.ts`, which compares the four fields one by
one). The limit it sent back is the station's own, maxCost 2, so it took two equal limits for different ones.

## 27. Hubject's test service: its TLS certificate has expired

**Tests:** TC_A_12 and TC_M_26. As in the 2.0.1 suite ([FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md), section 27):
Hubject's TLS certificate expired on 2026-12-06 at 23:59:59 UTC, CitrineOS's calls to it fail with "certificate has
expired", and CitrineOS sent no CertificateSignedRequest in TC_A_12 ("The CSMS did not send CertificateSignedRequest
within 30 s") and answered TC_M_26 with Failed. Both passed in the run of 2026-12-06. Not a failure of CitrineOS, nor
of tzi-OCTT or the setup here.
