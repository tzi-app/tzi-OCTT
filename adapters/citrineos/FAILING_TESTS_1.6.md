# Why OCPP 1.6 tests fail against CitrineOS

In the full run of 2026-12-07 (12:20 - 12:31) against CitrineOS v2.1.0, with the tzi-OCTT and the adapter of this
commit, 56 of the 76 OCPP 1.6 tests pass and 20 fail, the same as in the run of 2026-12-06. All 20 fail on CitrineOS: 18 on features it lacks over
OCPP 1.6 (it has most of them over 2.0.1), and 2 on a bug. None fails on tzi-OCTT or on the setup here. The
[README](README.md#result) sums up the three suites.

A reason has the same number in the three reports; this one has the reasons of the 1.6 suite. They give
the evidence: the bridge log, the CitrineOS log (`docker logs`; times are local, UTC+2) and CitrineOS's source (paths
under `packages/` of citrineos-core v2.1.0). It comes from the runs of 2026-12-04 and 2026-12-05, which failed these
20 tests at the same step as the run of 2026-12-06.

| Test | Name | Fails at | Reason | Kind |
|---|---|---|---|---|
| TC_046 | Reservation of a Connector - Transaction | ReserveNow | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_047 | Reservation of a Connector - Expire | ReserveNow | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_048_1 | Reservation of a Connector - Faulted | ReserveNow | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_048_2 | Reservation of a Connector - Occupied | ReserveNow | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_048_3 | Reservation of a Connector - Unavailable | ReserveNow | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_048_4 | Reservation of a Connector - Rejected | ReserveNow | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_049 | Reservation of a Charge Point - Transaction | ReserveNow (connectorId 0) | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_051 | Cancel Reservation | ReserveNow, before the CancelReservation | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_052 | Cancel Reservation - Rejected | ReserveNow, before the CancelReservation | 1. No ReserveNow over 1.6 | Missing in CitrineOS |
| TC_074 | Update Charge Point Certificate by request of Central System | ExtendedTriggerMessage | 2. No certificate management over 1.6 | Missing in CitrineOS |
| TC_075_1 | Install a certificate on the Charge Point - ManufacturerRootCertificate | InstallCertificate | 2. No certificate management over 1.6 | Missing in CitrineOS |
| TC_075_2 | Install a certificate on the Charge Point - CentralSystemRootCertificate | InstallCertificate | 2. No certificate management over 1.6 | Missing in CitrineOS |
| TC_076 | Delete a specific certificate from the Charge Point | InstallCertificate, before GetInstalledCertificateIds and DeleteCertificate | 2. No certificate management over 1.6 | Missing in CitrineOS |
| TC_077 | Invalid ChargePointCertificate Security Event | ExtendedTriggerMessage | 2. No certificate management over 1.6 | Missing in CitrineOS |
| TC_078 | Invalid CentralSystemCertificate Security Event | InstallCertificate | 2. No certificate management over 1.6 | Missing in CitrineOS |
| TC_079 | Get Security Log | GetLog | 3. No GetLog over 1.6 | Missing in CitrineOS |
| TC_073 | Update Charge Point Password for HTTP Basic Authentication | Step 3, the reconnect with the new password | 4. Keeps the old 1.6 password | Missing in CitrineOS |
| TC_083 | Upgrade Charge Point Security Profile - Accepted | Steps 11-12, the reconnect with profile 2 | 5. No record of a station's security profile | Missing in CitrineOS |
| TC_080 | Secure Firmware Update | SignedUpdateFirmware | 22. SignedUpdateFirmware schema not registered | CitrineOS bug |
| TC_081 | Secure Firmware Update - Invalid Signature | SignedUpdateFirmware | 22. SignedUpdateFirmware schema not registered | CitrineOS bug |

"Fails at" names the Manual Action or the step where the test failed. A test that fails at its first Manual Action
shows nothing about its later steps; the sections say what those would need from CitrineOS as well.

## 1. Reservations: no ReserveNow over 1.6

**Tests:** TC_046, TC_047, TC_048_1 - TC_048_4, TC_049, TC_051, TC_052. Each starts with a ReserveNow.req, for
connector 1 or, in TC_049, connectorId 0. TC_051 and TC_052 then need a CancelReservation.req.

**What happened:** the bridge answered each trigger 501, "CitrineOS has no endpoint that sends ReserveNow over OCPP
1.6" (bridge log, 23:39:05 - 23:41:16, one per test). No ReserveNow.req came, and each test ended with a
TimeoutError.

**Why:** CitrineOS's OCPP 1.6 REST API (`ocpp/src/apis/ocpp/1.6/`) sends 18 actions: ChangeAvailability,
ChangeConfiguration, ClearCache, ClearChargingProfile, DataTransfer, GetCompositeSchedule, GetConfiguration,
GetDiagnostics, GetLocalListVersion, RemoteStartTransaction, RemoteStopTransaction, Reset, SendLocalList,
SetChargingProfile, SignedUpdateFirmware, TriggerMessage, UnlockConnector and UpdateFirmware. ReserveNow and
CancelReservation are not among them, although CitrineOS has their 1.6 schemas (`OCPP1_6_CALL_SCHEMA_RECORD` in
`base/src/interfaces/schema/mapping-schema.ts`). Over OCPP 2.0.1 it supports reservations: block H passed 9 of 9 in
the same run.

Reservation is one of the OCPP 1.6 feature profiles that an implementation chooses whether to support (OCPP 1.6,
3.3). These test cases apply to a Central System that supports it over 1.6.

## 2. Certificate management of the security extension: none over 1.6

**Tests:**
- TC_075_1, TC_075_2: an InstallCertificate.req.
- TC_076: an InstallCertificate.req, then GetInstalledCertificateIds.req and DeleteCertificate.req.
- TC_078: an InstallCertificate.req with an invalid certificate, which the station reports in a
  SecurityEventNotification.req.
- TC_074, TC_077: an ExtendedTriggerMessage.req (SignChargePointCertificate). The station then sends a
  SignCertificate.req, and the Central System a CertificateSigned.req. In TC_077 the certificate is invalid, and the
  station reports it in a SecurityEventNotification.req.

**What happened:** the bridge answered each trigger 501: "CitrineOS has no endpoint that sends InstallCertificate
over OCPP 1.6" (TC_075_1, TC_075_2, TC_076, TC_078) and "... ExtendedTriggerMessage over OCPP 1.6" (TC_074, TC_077),
between 23:41:55 and 23:43:16. Each test ended with a TimeoutError.

**Why:** none of ExtendedTriggerMessage, SignCertificate, CertificateSigned, InstallCertificate,
GetInstalledCertificateIds and DeleteCertificate is in CitrineOS's 1.6 REST API or in its 1.6 schema record. Of the
messages of the security whitepaper ("Improved security for OCPP 1.6-J"), the record has SecurityEventNotification
only. CitrineOS checks every incoming CALL against that record (`_onCall` in `ocpp/src/modules/ocpp-router/router.ts`)
and answers one that it has no schema for with a CALLERROR. So the station's SignCertificate.req in TC_074 and
TC_077 would be refused as well. Over OCPP 2.0.1 CitrineOS manages certificates: block M passes 17 of 18 (the other is
TC_M_28, reason 12 of [FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md)).

## 3. Security log: no GetLog over 1.6

**Test:** TC_079: a GetLog.req (SecurityLog). The station then sends LogStatusNotification.req messages.

**What happened:** the bridge answered 501, "CitrineOS has no endpoint that sends GetLog over OCPP 1.6" (23:43:32).
The test ended with a TimeoutError.

**Why:** neither GetLog nor LogStatusNotification is in CitrineOS's 1.6 REST API or schema record. Over OCPP 2.0.1,
block N passes 30 of 30 (TC_N_18 fails at times, on reason 24 of [FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md)).

## 4. Password update: CitrineOS keeps the old password

**Test:** TC_073: the Central System sends a ChangeConfiguration.req with a new AuthorizationKey. The station
accepts, disconnects, and connects again with the new password (security whitepaper, use case A01).

**What happened** (run of 2026-12-05, 04:14): CitrineOS sent the ChangeConfiguration.req (bridge log, 04:18:44), and the
station answered Accepted. CitrineOS then refused the station's three connection attempts with the new password,
"Unauthorized CP16_SP1" in its log (04:18:45, 04:18:46 and 04:18:49), and the test failed with "server rejected
WebSocket connection: HTTP 401". In the run of 2026-12-04 the station connected at port 8443, where the same refusal
arrived cut short (see 7), and the test reported "did not receive a valid HTTP response" instead.

**Why:** CitrineOS checks the password that it stores as the station's `SecurityCtrlr.BasicAuthPassword`
(`ocpp/src/transport/network-connection/authenticator/basic-authentication-filter.ts`). Sending a 1.6
ChangeConfiguration does not change it. CitrineOS's own password command, `POST /setStationPassword`
(`ocpp/src/apis/commands/set-station-password-endpoint.ts`), works as follows:
- With `setOnCharger` false, it sends the password in a SetVariablesRequest, which it allows for OCPP 2.0.1 and 2.1
  stations only.
- With `setOnCharger` true, it only stores the password.

So over OCPP 1.6, CitrineOS has no single action that changes the password both on the station and in its own
records.

The whitepaper's A01.FR.03 applies once the station has answered Accepted: "The Central System SHALL assume that
the authorization key change was successful, and no longer accept the credentials previously used by the Charge
Point." CitrineOS keeps accepting the old password and refuses the new one.

The test reconnects with the new password: the one that the AuthorizationKey represents, the bytes of its
hexadecimal digits, as the test case's validation describes the value ("the hex encoded representation of the basic
authentication password the Charge Point needs to use when connecting"; the whitepaper stores the password in the
AuthorizationKey, "Hexadecimal represented", A00.FR.205). In the runs above the test still sent the hex string
itself. CitrineOS refuses either: it keeps the old password.

## 5. Security profile upgrade: no downgrade check for 1.6

**Test:** TC_083: a ChangeConfiguration.req (SecurityProfile 3) and a hard Reset. The station connects with
security profile 3 (steps 5-6), then tries profile 2 again (step 11). The Central System must refuse that (step 12).
The whitepaper's A05.FR.09 says the Central System "SHALL NOT allow the Charge Point to connect with a lower security
profile anymore".

**What happened** (2026-12-06): CitrineOS refused the first profile 2 attempt (port 8443), as "New connection
attempted for already connected identifier 1:CP16_SP2": it had not yet let go of the profile 3 connection, which the
test had closed a moment earlier (README, "Known limitations"). That refusal arrived cut short ("did not receive a
valid HTTP response"; README, "Known limitations").
The station tried again 0.7 s later, as it reconnects, and CitrineOS accepted the connection: "Central System accepted a
connection with security profile 2 after the upgrade to 3 (A05.FR.09); any refusal before it did not last". Step 12
passes only on a refusal that lasts, since a tzi-OCTT change to the test of 2026-12-06. Before that change, the runs of
2026-12-04 and 2026-12-05 failed the test on the cut-short refusal.

**Why:** CitrineOS has no downgrade check for OCPP 1.6 stations.

It runs five checks on a connection, in this order: unknown station, already connected, network profile, Basic Auth,
client certificate. The network profile check (`ocpp/src/transport/network-connection/authenticator/
network-profile-filter.ts`) reads the 2.0.1 device-model variable `OCPPCommCtrlr.NetworkConfigurationPriority`. It
compares the listener's security profile with the profiles of the network configurations listed there. A 1.6
station has no such variable, so the check lets every one of its connections through. CitrineOS logged "Has no
configuration slots configured" for each 1.6 connection of the run. It does not record a 1.6 SecurityProfile change.

Checked on 2026-12-05 as well: after the run, CitrineOS still accepted CP16_SP2 at security profile 2 (`HTTP/1.1 101
Switching Protocols`).

## 22. Signed firmware update: CitrineOS cannot send its own SignedUpdateFirmware

**Tests:** TC_080, TC_081: a SignedUpdateFirmware.req. The station then reports its progress in
SignedFirmwareStatusNotification.req messages; in TC_081 the last one says InvalidSignature.

**What happened:** the bridge called CitrineOS's 1.6 SignedUpdateFirmware endpoint, and CitrineOS answered HTTP 500,
"Invalid message format" (the bridge answered 502, at 23:43:48 and 23:44:04). CitrineOS logged "No schema found for
action SignedUpdateFirmware" (23:43:48.549).

**Why:** CitrineOS has the endpoint (`ocpp/src/apis/ocpp/1.6/configuration.ts`, line 25) and the JSON schemas
(`SignedUpdateFirmwareRequest.json` and `SignedFirmwareStatusNotificationRequest.json` in
`types/src/ocpp/model/1.6/schemas/`). But `OCPP1_6_CALL_SCHEMA_RECORD` registers neither. CitrineOS validates each
outgoing and incoming CALL against that record (`validateOCPPRequest` in
`base/src/interfaces/modules/ocpp-validator.ts`), and a message without a schema there is invalid. So CitrineOS
refuses to send its own SignedUpdateFirmware.req. It would also answer the station's
SignedFirmwareStatusNotification.req with a CALLERROR. Over OCPP 2.0.1, CitrineOS updates firmware with signatures:
block L passed 19 of 19.
