# AGENTS.md

tzi-OCTT plays the Charging Station side of the OCA OCTT test cases against a CSMS: OCPP 1.6J, 2.0.1 and, experimental,
2.1. Each test file is one OCTT test case, written from its official description, which its docstring holds:
`1.6/test_tc_<id>_csms.py`, `2.0.1/<block>/test_tc_<id>_csms.py` and `2.1/<block>/test_tc_<id>_csms.py`.

Install: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.

There are two jobs here. If the request does not say which one, ask.

## Job 1: set up a CSMS for the tests

Someone wants their CSMS to pass the tests, or to know where it fails.

### Rules

- **Change the CSMS and the settings, never the tests.** A failing test is a finding about the CSMS or its setup. If
  you think a test is wrong, say why, with the test case and the OCPP requirement, and leave the test as it is.
- **Change settings with environment variables.** Every setting has a default in `pytest.ini`, and an environment
  variable of the same name overrides it.
- **Use a CSMS that is meant for testing.** The tests change its data: station passwords and security profiles, ID
  tokens, transactions.
- **Give every CSMS the same test data.** Provision the stations, ID tokens, groups and tariff of
  `docs/csms_setup.yaml`, through `csms_setup.py`, which applies the settings, as the provisioners under `adapters/`
  do. Do not keep a list of your own, and do not change the data for one CSMS: results are comparable only with
  the same data. What differs per CSMS is only its addresses, its PKI (the V2G roots) and values that an external
  service of the CSMS checks, such as a VAT number.
- **Run pytest from the repository root**, since the certificate paths in `pytest.ini` are relative to it.
- **Run one pytest session at a time.** Every session uses the same station IDs, and the CSMS keeps state per station.
- **Run each suite in its own session.** `1.6`, `2.0.1` and `2.1` have modules with the same names.

### What to read

| File | What it has |
|---|---|
| `CSMS_SETUP.md` | The setup in ten steps, each with a check. Start here |
| `docs/csms_setup.yaml` | The same requirements as data: addresses, TLS, stations, ID tokens, tariffs, ISO 15118 trust. `csms_setup.py` reads it with the settings applied |
| `docs/trigger_api.openapi.yaml` | The trigger API: the HTTP endpoints through which the tests make the CSMS send its own requests |
| `DEBUGGING.md` | Reading the OCPP messages of a failing test |
| `2.1/OPEN_QUESTIONS.md` | OCPP 2.1, which `CSMS_SETUP.md` does not cover yet: the choices the tests make, and the settings they added (part 3) |
| `adapters/citrineos/` | A run against CitrineOS, which has no trigger API: `bridge.py` serves it through CitrineOS's operator API, and `provision.py` loads the test data. Its README says why each failing test fails |

### How to work

1. Do the steps of `CSMS_SETUP.md` in order. Run each step's check, and go on when it prints what the step says.
2. The trigger API (step 7) is the largest part. Build it from `docs/trigger_api.openapi.yaml`. A CSMS with an operator
   API can also serve it from a separate bridge, as `adapters/citrineos/bridge.py` does.
3. Run one block at a time, then whole suites (step 9).
4. For a failure, run the test alone with `--log-messages` and compare the messages with the test's docstring, which
   also lists the OCPP requirements it checks. The option writes to the terminal, so without one, run pytest under
   `script` (`DEBUGGING.md`).
5. Sort each failure: the setup (troubleshooting in `CSMS_SETUP.md`), the trigger API, or what the CSMS does. Fix the
   setup and the trigger API. Fix what the CSMS does if that is your task, or else report it.
6. Before a rerun, restore what the tests changed (step 10).

**Done** when every check of `CSMS_SETUP.md` prints what it should, and you can say why each remaining failure fails:
a feature the CSMS lacks, a bug in it, or a test that you think is wrong.

## Job 2: work on tzi-OCTT

- **A test follows its OCTT test case description, and sends only what OCPP defines.** Where the description is
  unclear or disagrees with the specification, follow the specification, and record the choice (for 2.1, in
  `2.1/OPEN_QUESTIONS.md`).
- **Check a change against the simulators**, `2.0.1/csms.py` and `2.1/csms.py` (README, "CSMS Simulator"). They exist
  to run the tests, not to be a CSMS: add to them only what a test needs. If their default ports are taken, by a CSMS
  of the user's for example, give them other ports rather than stopping what runs there.
- **When you change what a test sends, check everything that has to agree with it**, such as a certificate's CN and the
  serial number that the station boots with.
- **Keep the tests and the docs neutral about CSMSs.** What belongs to one CSMS goes in its directory under
  `adapters/`; the docs outside it only point there. Describe a test fix by the OCPP rule it follows.
- **Commit samples, not the tools that make them.** The EV requests in `certs/ev_certificate_requests.json` are such
  samples. `generate_certs.sh` and `generate_contract_certs.sh` are there for users who need certificates of their own.
- **Keep the descriptions in step.** A trigger API change goes into `docs/trigger_api.openapi.yaml`, step 7 of
  `CSMS_SETUP.md` (part 2 of `2.1/OPEN_QUESTIONS.md` for 2.1), and the simulators. A new or changed setting goes into
  `pytest.ini`, the settings reference of `CSMS_SETUP.md`, and `docs/csms_setup.yaml` if the CSMS has to match it.
  `python csms_setup.py check` finds where `docs/csms_setup.yaml` and `pytest.ini` disagree.
- **Commit messages** name the test case or the area, then the change, then the OCPP requirement:
  `TC_A_19: boot with the serial number of the renewed certificate (B01.FR.11)`. No AI attribution lines in commits or
  pull requests.
