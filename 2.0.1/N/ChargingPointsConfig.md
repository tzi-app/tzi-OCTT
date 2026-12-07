# Charging Points Configuration - N (Diagnostics)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 30 tests of block N play a Charging Station against your CSMS: log uploads (N01), monitoring reports, bases,
monitors, levels and their clearing (N02–N06), alert and periodic events (N07, N08), and customer information (N09,
N10). [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup of your CSMS, and
[docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the tests of block N use of it.
Each test's docstring lists its settings, and the `.mermaid` file next to it shows its messages.

| Use case | Tests |
|---|---|
| N01 Retrieve Log Information | TC_N_25, TC_N_34, TC_N_35, TC_N_36 |
| N02 Get Monitoring report | TC_N_01, TC_N_02, TC_N_03, TC_N_47, TC_N_60 |
| N03 Set Monitoring Base | TC_N_05 |
| N04 Set Variable Monitoring | TC_N_08, TC_N_09 |
| N05 Set Monitoring Level | TC_N_16, TC_N_17 |
| N06 Clear / Remove Monitoring | TC_N_18, TC_N_44 |
| N07 Alert Event | TC_N_21, TC_N_48, TC_N_49, TC_N_50 |
| N08 Periodic Event | TC_N_24 |
| N09 Get Customer Information | TC_N_27, TC_N_28, TC_N_29 |
| N10 Clear Customer Information | TC_N_30, TC_N_31, TC_N_32, TC_N_46, TC_N_62, TC_N_63 |

## Station

Every test connects as one station, registered as
[step 3 of the setup](../../CSMS_SETUP.md#step-3--register-the-charging-stations) describes:

| Setting | Default | What it is |
|---|---|---|
| `CP201_SP1` | `CP201_SP1` | The station ID. Security profile 1: Basic Auth, with the station ID as user name |
| `BASIC_AUTH_CP_PASSWORD` | `test1234test1234` | The station's Basic Auth password |
| `CSMS_ADDRESS` | `wss://localhost:9000` | The address of the CSMS |
| `CSMS_ADDRESS_SP1` | empty: `CSMS_ADDRESS` | The address of security profile 1. The station connects at `<address>/<station ID>` |
| `TLS_CA_CERT` | `certs/ca.pem` | At a `wss://` address, the CA certificate that verifies the CSMS's server certificate |

- The WebSocket subprotocol is `ocpp2.0.1`.
- The station has no client certificate: security profile 1 does not use one. At a `ws://` address it connects
  without TLS.
- No block N test uses the other stations, `CSMS_ADDRESS_SP2`, `CSMS_ADDRESS_SP3` or a client certificate.

## EVSE and connector

The tests name EVSE `CONFIGURED_EVSE_ID` (default 1) in the monitors that they have your CSMS set or report, and in
the events that the station sends. TC_N_02 uses EVSE 1, as its test case does, whatever `CONFIGURED_EVSE_ID` is. No
test reports a connector status or starts a transaction.

## ID tokens and customers

| Token | Type | Status at the CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `AABBCC01` | ISO14443 | Accepted | GROUP001 | `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | TC_N_27–TC_N_32, TC_N_46 |

Add it as [step 4](../../CSMS_SETUP.md#step-4--add-the-id-tokens) describes. These tests have your CSMS ask the
station for the data of the customer of this idToken, or to clear it, and check the idToken in the request. TC_N_46
first has your CSMS install a local authorization list with it.

The other two customer tests refer to the customer in another way:

- TC_N_62: by customerIdentifier `OpenChargeAlliance`, the value of its test case.
- TC_N_63: by customerCertificate, the hash data (SHA256) of the contract certificate `certs/contract_leaf.pem`,
  issued by `certs/contract_sub_ca.pem`. Its CN is the eMAID of
  [step 6](../../CSMS_SETUP.md#step-6--set-up-iso-15118-contract-certificates-and-ocsp).

## Settings of the block

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CONFIGURED_EVSE_ID` | `1` | `<Configured evseId>`: the EVSE of the monitors and the events | TC_N_03, TC_N_08, TC_N_09, TC_N_21, TC_N_24, TC_N_50, TC_N_60 |
| `VALID_ID_TOKEN`, `VALID_ID_TOKEN_TYPE` | `AABBCC01`, `ISO14443` | `<Configured valid_idtoken_idtoken>`, `<Configured valid_idtoken_type>`: the idToken of the customer | TC_N_27–TC_N_32, TC_N_46 |

The general run settings, such as `CSMS_TRIGGER_ADDRESS` and `CSMS_ACTION_TIMEOUT`, are in the
[settings reference](../../CSMS_SETUP.md#reference-all-settings). TC_N_46 also uses `CSMS_NO_ACTION_WAIT` (default 5):
it waits that many seconds for your CSMS to update the local authorization list by itself (N10.FR.02), before it asks
for the update through the trigger API.

## Trigger API

The tests make your CSMS send its requests through the trigger API, under `/api/octt/2.0.1/<station ID>/`
([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). The bodies have the field names of the OCPP
messages.

| Test | Endpoint | Body | The station answers |
|---|---|---|---|
| TC_N_01, TC_N_02, TC_N_03, TC_N_60 | `get-variables` | `MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring]` (the Memory State) | 3 |
| TC_N_01 | `call/GetMonitoringReport` | requestId 1, monitoringCriteria DeltaMonitoring; then requestId 2, ThresholdMonitoring | EmptyResultSet; then Accepted and a NotifyMonitoringReportRequest |
| TC_N_02 | `call/GetMonitoringReport` | requestId 1, componentVariable ChargingStation Power; then requestId 2, EVSE 1 AvailabilityState | EmptyResultSet; then Accepted and a NotifyMonitoringReportRequest |
| TC_N_03 | `call/GetMonitoringReport` | requestId 1, DeltaMonitoring and EVSE `CONFIGURED_EVSE_ID` AvailabilityState; then requestId 2, ThresholdMonitoring and ChargingStation Power | EmptyResultSet; then Accepted and a NotifyMonitoringReportRequest |
| TC_N_60 | `call/GetMonitoringReport` | requestId 1, ThresholdMonitoring and Power of ChargingStation and EVSE `CONFIGURED_EVSE_ID`; then requestId 2, DeltaMonitoring and AvailabilityState of both | EmptyResultSet; then Accepted and a NotifyMonitoringReportRequest |
| TC_N_47 | `call/GetMonitoringReport` | requestId 1, without monitoringCriteria and componentVariable | Accepted and a NotifyMonitoringReportRequest |
| TC_N_05 | `call/SetMonitoringBase` | monitoringBase All, then FactoryDefault, then HardWiredOnly | Accepted |
| TC_N_08 | `call/SetVariableMonitoring` | one monitor: value 1, type Delta, severity 8, EVSE `CONFIGURED_EVSE_ID` AvailabilityState | Accepted, with the id it gives the monitor |
| TC_N_09 | `call/SetVariableMonitoring` | the monitor of TC_N_08, and the same on ChargingStation AvailabilityState | Accepted for both, with their ids |
| TC_N_16, TC_N_17 | `call/SetMonitoringLevel` | severity 4 | Accepted (TC_N_16), Rejected (TC_N_17) |
| TC_N_18 | `get-variables` | `MonitoringCtrlr.ItemsPerMessage[ClearVariableMonitoring]` (step 1) | 3 |
| TC_N_18 | `clear-variable-monitoring` | ids 1, 2, 3 and 4, one more than the limit | NotFound for each id |
| TC_N_44 | `call/ClearVariableMonitoring` | id [1] | Rejected |
| TC_N_25 | `call/GetLog` | logType DiagnosticsLog, requestId 1, log.remoteLocation `https://example.com/logs` | Accepted, then LogStatusNotifications Uploading and Uploaded |
| TC_N_34 | `call/GetLog` | as TC_N_25 | Rejected |
| TC_N_35 | `call/GetLog` | as TC_N_25, with logType SecurityLog | Accepted, then LogStatusNotifications Uploading and Uploaded |
| TC_N_36 | `call/GetLog` | as TC_N_25; then the same with requestId 2, during the upload | Accepted and Uploading; then AcceptedCanceled, and the LogStatusNotifications AcceptedCanceled (first request), Uploading and Uploaded (second) |
| TC_N_27, TC_N_28, TC_N_29 | `call/CustomerInformation` | requestId 1, report true, clear false, idToken `VALID_ID_TOKEN` | Accepted and a NotifyCustomerInformationRequest: with data (TC_N_27), with none (TC_N_28); Rejected (TC_N_29) |
| TC_N_30, TC_N_31 | `call/CustomerInformation` | requestId 1, report true, clear true, idToken `VALID_ID_TOKEN` | Accepted and a NotifyCustomerInformationRequest: with the cleared data (TC_N_30), with none (TC_N_31) |
| TC_N_32 | `call/CustomerInformation` | requestId 1, report false, clear true, idToken `VALID_ID_TOKEN` | Accepted and a NotifyCustomerInformationRequest that the data was cleared |
| TC_N_46 | `call/SendLocalList` | updateType Full, a new versionNumber, `VALID_ID_TOKEN` with idTokenInfo status Accepted (the Memory State) | Accepted |
| TC_N_46 | `call/CustomerInformation` | requestId 1, report true, clear true, idToken `VALID_ID_TOKEN` | Accepted and a NotifyCustomerInformationRequest with the cleared data |
| TC_N_46 | `call/SendLocalList` | only if your CSMS has not sent it by itself: updateType Differential, the versionNumber of the Memory State + 1, `VALID_ID_TOKEN` without idTokenInfo | Accepted |
| TC_N_62 | `call/CustomerInformation` | requestId 1, report true, clear true, customerIdentifier `OpenChargeAlliance` | Accepted and a NotifyCustomerInformationRequest with the cleared data |
| TC_N_63 | `call/CustomerInformation` | requestId 1, report true, clear true, customerCertificate: the hash data of `certs/contract_leaf.pem` | Accepted and a NotifyCustomerInformationRequest with the cleared data |

- `clear-variable-monitoring` leaves the split to your CSMS: TC_N_18 checks that no ClearVariableMonitoringRequest
  has more than 3 ids (N06.FR.04), and that the requests together have each id once.
- The versionNumber of the Memory State of TC_N_46 is higher than any that the tests asked for before, also in an
  earlier run: the seconds since 1970, as in the block D tests.
- TC_N_21, TC_N_24, TC_N_48, TC_N_49 and TC_N_50 call no endpoint. The station sends NotifyEventRequests, which your
  CSMS answers with an empty NotifyEventResponse (N07.FR.03, N08.FR.02).

## Boots and changes at the CSMS

- No test of block N boots the station: none of their test cases has a boot step.
- No test changes what [step 10](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) restores. The tests
  need `CP201_SP1` as step 3 registers it: restore it first after TC_A_09 or TC_A_10, which change its password, or
  TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1, which upgrades it to security profile 2.
- The CustomerInformationRequests with clear true ask the station to clear the customer's data. The tests after them
  still need `AABBCC01` at your CSMS as step 4 adds it.
- TC_N_46 has your CSMS install a local authorization list on the station and then remove `VALID_ID_TOKEN` from it
  (a Differential update without idTokenInfo, D01.FR.17).
