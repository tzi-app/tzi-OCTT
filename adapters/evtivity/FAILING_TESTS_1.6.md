# Why OCPP 1.6 tests fail against EVtivity CSMS

In the full run of 2026-12-14 (13:42 - 13:44) against EVtivity v0.1.53, with the tzi-OCTT and the adapter of this
commit, 73 of the 76 OCPP 1.6 test results pass and 3 fail, all on EVtivity: 2 on a feature it lacks and 1 on a bug.
None fails on the setup or on tzi-OCTT. The [README](README.md#result) sums up the three suites.

A reason has the same number in the three reports; this one has the reasons of the 1.6 suite. They give the
evidence: the bridge log, the EVtivity log (`docker logs evtivity-ocpp-1`), EVtivity's source (paths under `packages/`
of evtivity-csms v0.1.53), the OCPP 1.6 Security Whitepaper (edition 4) and OCPP-J 1.6, and the 1.6 test cases.

| Test | Name | Fails at | Reason | Kind |
|---|---|---|---|---|
| TC_086 | TLS - server-side certificate - Valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_087 | TLS - Client-side certificate - valid certificate | The handshake with TLS_RSA_WITH_AES_128_GCM_SHA256 | 1. One server certificate, no RSA one | Missing in EVtivity |
| TC_088 | WebSocket Subprotocol negotiation | The answer to the HTTP upgrade | 15. HTTP 400 for a subprotocol it does not support | EVtivity bug |

Reasons 1 and 15 are in [FAILING_TESTS_2.0.1.md](FAILING_TESTS_2.0.1.md): the same TLS listener and the same
handshake check serve the three OCPP versions.
