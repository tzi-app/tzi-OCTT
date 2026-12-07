# Charging Points Configuration - M (Certificate Management)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 18 tests of block M play a Charging Station against your CSMS: the installation (M05), retrieval (M03) and
deletion (M04) of certificates on the station, the status of a certificate (M06), and the ISO 15118 certificate
installation and update of an EV (M01, M02). [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup of your CSMS,
and [docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the tests of block M use
of it. Each test's docstring lists its settings, and the `.mermaid` file next to it shows its messages.

## Station

Every test connects as one station, registered as step 3 of the setup describes:

| Setting | Default | What it is |
|---|---|---|
| `CP201_SP1` | `CP201_SP1` | The station ID. Security profile 1: Basic Auth, with the station ID as username |
| `BASIC_AUTH_CP_PASSWORD` | `test1234test1234` | The station's Basic Auth password |
| `CSMS_ADDRESS` | `wss://localhost:9000` | The address of the CSMS |
| `CSMS_ADDRESS_SP1` | empty: `CSMS_ADDRESS` | The address of security profile 1. The station connects at `<address>/<station ID>` |
| `TLS_CA_CERT` | `certs/ca.pem` | At a `wss://` address, the CA certificate that verifies the CSMS's server certificate |

- The WebSocket subprotocol is `ocpp2.0.1`.
- The station has no client certificate: security profile 1 does not use one. At a `ws://` address it connects
  without TLS.

## EVSE, connector and ID tokens

The tests of block M start no transaction: they use no EVSE, connector or ID token.

## Settings of the block

The tests read no settings beyond those of the station. The certificates that they ask your CSMS to install, and
whose hash data the station reports as installed, are "the configured certificate" of each certificateType: files in
`certs/`, or root certificates made for the test run (`utils.configured_certificate`,
`utils.certificate_hash_data_chain`).

| certificateType | The configured certificate | Tests |
|---|---|---|
| CSMSRootCertificate | `certs/ca.pem` | TC_M_01, TC_M_05, TC_M_12, TC_M_17, TC_M_18, TC_M_20, TC_M_21 |
| ManufacturerRootCertificate | A root certificate made for the test run (CN `TZI OCTT Manufacturer Root CA`) | TC_M_02, TC_M_13, TC_M_17, TC_M_18 |
| V2GRootCertificate | `certs/v2g_root_ca.pem` | TC_M_03, TC_M_14, TC_M_18 |
| MORootCertificate | A root certificate made for the test run (CN `TZI OCTT MO Root CA`) | TC_M_04, TC_M_16, TC_M_18 |
| V2GCertificateChain | `certs/contract_leaf.pem`, with its sub-CA `certs/contract_sub_ca.pem` as child certificate (M03.FR.05) | TC_M_15, TC_M_18 |

- The station hashes with SHA256. TC_M_12 and TC_M_20 go through SHA256, SHA384 and SHA512, a round each.
- TC_M_19 asks for a ManufacturerRootCertificate, and the station answers NotFound.
- The station keeps no certificates between tests: it answers from the configured certificates, whatever an earlier
  test installed or deleted.

## Mock services

TC_M_24, TC_M_26 and TC_M_28 start services of the Test System on the localhost of the machine they run on, over plain
HTTP. Your CSMS has to reach them
([step 6](../../CSMS_SETUP.md#step-6--set-up-iso-15118-contract-certificates-and-ocsp)).

| Test | Service | Address | What your CSMS does with it |
|---|---|---|---|
| TC_M_24 | OCSP responder (`mock_ocsp_responder.py`) | `http://localhost:19080` | Asks it for the status of `certs/contract_sub_ca.pem`, at the responderURL of the GetCertificateStatusRequest, and returns its OCSPResponse as ocspResult |
| TC_M_26, TC_M_28 | CPS proxy (`mock_cps_proxy.py`) | `http://localhost:19081` | Passes the Get15118EVCertificateRequest on, and returns its exiResponse |

- TC_M_24 checks that ocspResult is a base64 encoded DER OCSPResponse (RFC 6960). Your CSMS passes the response on,
  so it needs no trust in the V2G root for this test.
- The exiRequests of TC_M_26 and TC_M_28 are samples, in `certs/ev_certificate_requests.json`: an ISO 15118-2
  CertificateInstallationReq and CertificateUpdateReq. The tests check that exiResponse is base64 encoded.
- A CSMS that reaches its certificate provisioning service in another way needs an adapter for TC_M_26 and TC_M_28.

## Trigger API

Every test except TC_M_24, TC_M_26 and TC_M_28 asks your CSMS for its requests through the trigger API, under
`/api/octt/2.0.1/<station ID>/` ([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)): as its Manual
Action, or as the Manual Action of its reusable states. In those three tests the station sends the request.

| Test | Endpoint | Body | The station answers |
|---|---|---|---|
| TC_M_01–TC_M_04 | `call/InstallCertificate` | certificateType: the type of the test, certificate: its configured certificate | Accepted |
| TC_M_05 | `call/InstallCertificate` | certificateType CSMSRootCertificate, certificate `certs/ca.pem` | Failed |
| TC_M_12 | `call/GetInstalledCertificateIds`, three times | certificateType [CSMSRootCertificate] | Accepted, with the hash data of `certs/ca.pem`: SHA256, SHA384, then SHA512 |
| TC_M_13–TC_M_16 | `call/GetInstalledCertificateIds` | certificateType [the type of the test] | Accepted, with the hash data of the configured certificate |
| TC_M_17 | `call/GetInstalledCertificateIds` | certificateType [CSMSRootCertificate, ManufacturerRootCertificate] | Accepted, with an entry for each type |
| TC_M_18 | `call/GetInstalledCertificateIds` | empty: no certificateType | Accepted, with the hash data of all five types |
| TC_M_19 | `call/GetInstalledCertificateIds` | certificateType [ManufacturerRootCertificate] | NotFound, without certificateHashDataChain |
| TC_M_20 | `call/InstallCertificate`, then `delete-certificate`, in three rounds | As TC_M_01, then certificateType CSMSRootCertificate | Accepted, then the DeleteCertificateRequest Accepted |
| TC_M_21 | `call/InstallCertificate` (its Before state), then `delete-certificate` | As TC_M_01, then certificateType CSMSRootCertificate | Accepted, then the DeleteCertificateRequest Failed |

- The tests check the certificateType of each request. TC_M_01–04, TC_M_20 and TC_M_21 also check that the
  InstallCertificateRequest has the configured certificate, and TC_M_05 that it has a PEM encoded X.509 certificate.
- `delete-certificate`: your CSMS asks the station for its installed certificates (GetInstalledCertificateIdsRequest,
  for CSMSRootCertificate or without certificateType) and sends a DeleteCertificateRequest with the
  certificateHashData that the station reported, with the same hashAlgorithm (M04.FR.07). The tests check all four
  fields of the certificateHashData.

## Boots and changes at the CSMS

- No test of block M boots the station: none of their test cases has a boot step.
- No test changes what step 10 of the setup restores. The tests need `CP201_SP1` as step 3 registers it: restore
  it first after TC_A_09 or TC_A_10, which change its password, or TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1,
  which upgrades it to security profile 2.
- What your CSMS records about the certificates of the station, after TC_M_01–05, TC_M_20 and TC_M_21, does not
  change the tests that follow.
