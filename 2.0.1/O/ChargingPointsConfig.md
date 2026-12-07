# Charging Points Configuration - O (Display Message)

> **Scope Notice:** This configuration is intended only for the `tzi-OCTT` OCPP 2.0.1 test suite and is not intended for production or general-purpose CSMS deployments.

The 21 tests of block O play a Charging Station against your CSMS: display messages that your CSMS sets, also for a
transaction, gets, clears and replaces. [CSMS_SETUP.md](../../CSMS_SETUP.md) describes the setup of your CSMS, and
[docs/csms_setup.yaml](../../docs/csms_setup.yaml) has it as data. This page lists what the tests of block O use of it.
Each test's docstring lists its settings, and the `.mermaid` file next to it shows its messages.

| Use case | Tests |
|---|---|
| O01 Set DisplayMessage | TC_O_01, TC_O_13, TC_O_14, TC_O_17, TC_O_18, TC_O_19, TC_O_25, TC_O_26 |
| O02 Set DisplayMessage for Transaction | TC_O_06, TC_O_10, TC_O_27, TC_O_28 |
| O03 Get All DisplayMessages | TC_O_02, TC_O_03 |
| O04 Get Specific DisplayMessages | TC_O_07, TC_O_08, TC_O_09, TC_O_11 |
| O05 Clear a DisplayMessage | TC_O_04, TC_O_05 |
| O06 Replace DisplayMessage | TC_O_12 |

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
- No block O test uses the other stations, `CSMS_ADDRESS_SP2`, `CSMS_ADDRESS_SP3` or a client certificate.

## EVSE and connector

TC_O_06, TC_O_10, TC_O_27 and TC_O_28 run a transaction on connector `CONFIGURED_CONNECTOR_ID` (default 1) of EVSE
`CONFIGURED_EVSE_ID` (default 1): the Reusable State EnergyTransferStarted, after Authorized. The other tests send no
EVSE or connector messages.

## ID tokens

| Token | Type | Status at the CSMS | Group | Settings | Tests |
|---|---|---|---|---|---|
| `100000C01` | Central | Accepted | GROUP001 | `VALID_IDTOKEN_IDTOKEN`, `VALID_IDTOKEN_TYPE` | TC_O_06, TC_O_10, TC_O_27, TC_O_28 |

Add it as [step 4](../../CSMS_SETUP.md#step-4--add-the-id-tokens) describes. The Reusable State Authorized checks that
your CSMS answers the AuthorizeRequest and the TransactionEventRequest of the transaction with idTokenInfo status
Accepted. TC_O_06 checks the same in the TransactionEventResponse of StopAuthorized.

## Display messages

The display messages that the tests ask your CSMS to set, and those that the station holds, are made from the
settings below: id `CONFIGURED_DISPLAY_MESSAGE_ID`, priority `CONFIGURED_DISPLAY_MESSAGE_PRIORITY`, and content
`TZI OCTT display message` in format `CONFIGURED_DISPLAY_MESSAGE_FORMAT`. A test adds a state, a transactionId, a
startDateTime or an endDateTime where its test case has one.

- In TC_O_02, TC_O_04, TC_O_07, TC_O_08, TC_O_09, TC_O_11 and TC_O_12 the Memory State gives the station a display
  message. The station holds it from the start of the test: your CSMS does not set it. In TC_O_02, TC_O_07, TC_O_08
  and TC_O_09 the station reports it in a NotifyDisplayMessagesRequest.
- In TC_O_03 and TC_O_05 the station has no display message.
- A startDateTime is 60 seconds after the trigger API call, an endDateTime 600 seconds after it, so that it is still
  to come when your CSMS sends the message. The tests compare them with the request as moments.

## Settings of the block

| Setting | Default | What it is | Tests |
|---|---|---|---|
| `CONFIGURED_DISPLAY_MESSAGE_ID` | `1` | The id of the message that the tests ask your CSMS to set, or that the station holds (`<Configured_Id>`) | All except TC_O_03, TC_O_05 |
| `CONFIGURED_DISPLAY_MESSAGE_PRIORITY` | `NormalCycle` | `<Configured Priority>`: the priority of the message | All except TC_O_03, TC_O_04, TC_O_05, TC_O_11, TC_O_26 |
| `CONFIGURED_DISPLAY_MESSAGE_FORMAT` | `UTF8` | `<Configured Format>`: the format of its content | All except TC_O_03, TC_O_04, TC_O_05, TC_O_11, TC_O_19 |
| `CONFIGURED_DISPLAY_MESSAGE_STATE` | `Idle` | `<Configured State>`: the state in which it is shown | TC_O_01, TC_O_09, TC_O_18, TC_O_25 |
| `VALID_IDTOKEN_IDTOKEN`, `VALID_IDTOKEN_TYPE` | `100000C01`, `Central` | `<Configured valid_idtoken_idtoken>`, `<Configured valid_idtoken_type>`: the idToken of the transaction | TC_O_06, TC_O_10, TC_O_27, TC_O_28 |
| `CONFIGURED_EVSE_ID`, `CONFIGURED_CONNECTOR_ID` | `1`, `1` | `<Configured evseId>`, `<Configured connectorId>`: the EVSE and connector of the transaction | TC_O_06, TC_O_10, TC_O_27, TC_O_28 |
| `TRANSACTION_DURATION` | `5` | `<Configured Transaction Duration>`: how long the Reusable State StopAuthorized waits, in seconds | TC_O_06 |

- TC_O_19 sends format URI, the format that the station does not support.
- TC_O_26 sends priority NormalCycle, which its Manual Action names.
- The Purpose of TC_O_25 names the state Charging: set `CONFIGURED_DISPLAY_MESSAGE_STATE` to Charging to send that
  one.

The general run settings, such as `CSMS_TRIGGER_ADDRESS` and `CSMS_ACTION_TIMEOUT`, are in the
[settings reference](../../CSMS_SETUP.md#reference-all-settings).

## Trigger API

The tests make your CSMS send its requests through the trigger API, under `/api/octt/2.0.1/<station ID>/`
([step 7](../../CSMS_SETUP.md#step-7--implement-the-trigger-api)). The bodies have the field names of the OCPP
messages: the SetDisplayMessage bodies are `{"message": {...}}`, a MessageInfoType.

| Test | Endpoint | Body | The station answers |
|---|---|---|---|
| TC_O_01 | `call/SetDisplayMessage` | the message, with state `CONFIGURED_DISPLAY_MESSAGE_STATE` | Accepted |
| TC_O_06 | `call/SetDisplayMessage` | the message, with the transactionId of the station's transaction | Accepted |
| TC_O_10 | `call/SetDisplayMessage` | the message, with a new transactionId, which the station does not know | UnknownTransaction |
| TC_O_12 | `call/SetDisplayMessage` | the message of the Memory State, with new content | Accepted |
| TC_O_13 | `call/SetDisplayMessage` | the message, with a startDateTime | Accepted |
| TC_O_14 | `call/SetDisplayMessage` | the message, with an endDateTime | Accepted |
| TC_O_17 | `call/SetDisplayMessage` | the message | NotSupportedPriority |
| TC_O_18 | `call/SetDisplayMessage` | the message, with state `CONFIGURED_DISPLAY_MESSAGE_STATE` | NotSupportedState |
| TC_O_19 | `call/SetDisplayMessage` | the message, with format URI and the content `https://example.com/tzi-octt-display-message` | NotSupportedMessageFormat |
| TC_O_25 | `call/SetDisplayMessage` | the message, with state `CONFIGURED_DISPLAY_MESSAGE_STATE` | Accepted |
| TC_O_26 | `call/SetDisplayMessage` | the message, with priority NormalCycle | Rejected |
| TC_O_27 | `call/SetDisplayMessage` | the message, with the transactionId of the station's transaction and a startDateTime | Accepted |
| TC_O_28 | `call/SetDisplayMessage` | the message, with the transactionId of the station's transaction and an endDateTime | Accepted |
| TC_O_02 | `call/GetDisplayMessages` | requestId 1 | Accepted, then a NotifyDisplayMessagesRequest with its message |
| TC_O_03 | `call/GetDisplayMessages` | requestId 1 | Unknown |
| TC_O_07 | `call/GetDisplayMessages` | requestId 1, id [`CONFIGURED_DISPLAY_MESSAGE_ID`] | Accepted, then a NotifyDisplayMessagesRequest with its message |
| TC_O_08 | `call/GetDisplayMessages` | requestId 1, priority `CONFIGURED_DISPLAY_MESSAGE_PRIORITY` | Accepted, then a NotifyDisplayMessagesRequest with its message |
| TC_O_09 | `call/GetDisplayMessages` | requestId 1, state `CONFIGURED_DISPLAY_MESSAGE_STATE` | Accepted, then a NotifyDisplayMessagesRequest with its message |
| TC_O_11 | `call/GetDisplayMessages` | requestId 1, id [`CONFIGURED_DISPLAY_MESSAGE_ID` + 1000], an id that the station does not have | Unknown |
| TC_O_04 | `call/ClearDisplayMessage` | id `CONFIGURED_DISPLAY_MESSAGE_ID` | Accepted |
| TC_O_05 | `call/ClearDisplayMessage` | id 999, an id that the station does not have | Unknown |

TC_O_04 does not use the help method of its test case, a GetDisplayMessagesRequest before the
ClearDisplayMessageRequest: the trigger API call names the message to clear.

## Boots and changes at the CSMS

- No test of block O boots the station: none of their test cases has a boot step.
- No test changes what [step 10](../../CSMS_SETUP.md#step-10--reset-the-stations-before-a-rerun) restores. The tests
  need `CP201_SP1` as step 3 registers it: restore it first after TC_A_09 or TC_A_10, which change its password, or
  TC_A_19 with `CONFIGURED_SECURITY_PROFILE` 1, which upgrades it to security profile 2.
- TC_O_06 ends its transaction (Reusable State EVDisconnected). TC_O_10, TC_O_27 and TC_O_28 leave theirs running, as
  their test cases do: the station ends it at the end of the test
  ([step 9](../../CSMS_SETUP.md#step-9--run-the-tests)).
