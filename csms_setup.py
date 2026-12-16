#!/usr/bin/env python3
"""The test data of docs/csms_setup.yaml with the settings applied: what every CSMS under test gets.

docs/csms_setup.yaml lists what a CSMS needs for the tests, and names for each value the setting of pytest.ini whose
default it is. A run that overrides a setting with an environment variable overrides it here too, as pytest-env does
for the tests. A provisioner takes its stations, ID tokens and tariffs from here, so that every CSMS is tested with
the same data:

    from csms_setup import setup_data
    data = setup_data()
    data['stations'], data['id_tokens'], data['master_pass_group'], data['tariffs']

From the repository root, with the virtual environment of tzi-OCTT:

    python csms_setup.py check   checks docs/csms_setup.yaml against pytest.ini, and the ID tokens against the rules
                                 the tests rely on; exits with status 1 when something is wrong
    python csms_setup.py json    prints setup_data() as JSON, for provisioners in other languages
"""

import json
import os
import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent
SETUP_FILE = REPO_ROOT / 'docs' / 'csms_setup.yaml'
PYTEST_INI = REPO_ROOT / 'pytest.ini'

# Settings that hold data the CSMS has to have: a station ID, an ID token or its type, a group. docs/csms_setup.yaml
# has to name each of them.
CSMS_DATA_SETTING = re.compile(r'CP\d+_SP\d|.*ID_?TOKEN.*|GROUP_ID')
# An ISO14443 idToken is a card UID of 4 or 7 bytes, in hexadecimal (Part 2, IdTokenEnumType)
ISO14443_UID = re.compile(r'[0-9A-Fa-f]{8}|[0-9A-Fa-f]{14}')


def pytest_defaults(path=PYTEST_INI):
    """The defaults ("D:") of the settings in pytest.ini, by name."""
    defaults = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line.startswith('D:') and '=' in line:
            name, value = line[2:].split('=', 1)
            defaults[name.strip()] = value.strip()
    return defaults


def test_settings():
    """The settings of the tests: the defaults of pytest.ini, overridden by environment variables of the same name,
    as pytest-env does for the tests."""
    settings = pytest_defaults()
    for name in settings:
        if name in os.environ:
            settings[name] = os.environ[name]
    return settings


test_settings.__test__ = False  # not a test, should a test module import it


def load(path=SETUP_FILE):
    """docs/csms_setup.yaml as it is, without the settings applied."""
    with open(path) as setup_file:
        return yaml.safe_load(setup_file)


def setup_data(settings=None, raw=None):
    """The stations, ID tokens and tariffs of docs/csms_setup.yaml, with the settings applied.

    settings: the settings to apply; default test_settings(). raw: the parsed file; default load().

    Returns a dict:
      stations           [{id, ocpp, security_profile, authentication}]
      basic_auth_password, serial_number
      evse               {evse_id, connector_id, connector_type, number_of_evses}
      id_tokens          [{id_token, type, status, group, master_pass, prepaid_credit}]: group None when the token
                         is in none, prepaid_credit {amount, currency} or None
      master_pass_group  the group of the master pass idToken: the CSMS's master pass group
      tariffs            [{stations, kind, currency, price_per_kwh}], with the station IDs applied
    """
    settings = test_settings() if settings is None else settings
    raw = load() if raw is None else raw

    station_ids = {}
    stations = []
    for entry in raw['stations']['list']:
        station_id = _applied(entry, 'id', settings)
        station_ids[entry['id']] = station_id
        stations.append({'id': station_id, 'ocpp': entry['ocpp'], 'security_profile': entry['security_profile'],
                         'authentication': entry['authentication']})

    evse = raw['stations']['evse']
    id_tokens = [{
        'id_token': _applied(entry, 'id_token', settings),
        'type': _applied(entry, 'type', settings),
        'status': entry['status'],
        'group': _applied(entry, 'group', settings) if 'group' in entry else None,
        'master_pass': bool(entry.get('master_pass')),
        'prepaid_credit': entry.get('prepaid_credit'),
    } for entry in raw['id_tokens']['list']]
    master_pass = [token for token in id_tokens if token['master_pass']]

    return {
        'stations': stations,
        'basic_auth_password': _applied(raw['stations']['basic_auth'], 'password', settings),
        'serial_number': raw['stations']['serial_number']['value'],
        'evse': {field: int(_applied(evse, field, settings)) if isinstance(evse[field], int)
                 else _applied(evse, field, settings)
                 for field in ('evse_id', 'connector_id', 'connector_type', 'number_of_evses')},
        'id_tokens': id_tokens,
        'master_pass_group': master_pass[0]['group'] if master_pass else None,
        'tariffs': [{
            'stations': [station_ids.get(station, station) for station in entry['stations']],
            'kind': entry['kind'],
            'currency': entry.get('currency'),
            'price_per_kwh': entry.get('price_per_kwh'),
        } for entry in raw['tariffs']['list']],
    }


def _applied(entry, field, settings):
    """The value of a field of an entry: that of its setting, when `settings` names one, or else the file's."""
    name = entry.get('settings', {}).get(field)
    if isinstance(name, str):
        return settings[name]
    return entry[field]


def check(raw=None, defaults=None):
    """What is wrong with docs/csms_setup.yaml, as a list of sentences: empty when nothing is.

    - Every value that names a setting is that setting's default in pytest.ini.
    - Every setting of pytest.ini that holds CSMS data (a station ID, an ID token or its type, a group) is named.
    - The ID tokens keep the rules the tests rely on: one entry per idToken, ISO14443 tokens are card UIDs, every
      group is an Accepted token of its own, and the master pass is alone in its group (C16.FR.03).
    - The tariffs are for listed stations.
    """
    raw = load() if raw is None else raw
    defaults = pytest_defaults() if defaults is None else defaults
    problems = []

    named = set()
    for where, node in _with_settings(raw):
        for field, names in node['settings'].items():
            if field in node:
                value = node[field]
            elif field in node.get('values', {}):
                value = node['values'][field]
            else:
                problems.append(f'{where}: settings names {field}, which has no value')
                continue
            for name in [names] if isinstance(names, str) else names:
                named.add(name)
                if name not in defaults:
                    problems.append(f'{where}: {field} is the setting {name}, which pytest.ini does not have')
                elif _as_setting(value) != defaults[name]:
                    problems.append(f'{where}: {field} is {_as_setting(value)!r}, but the default of {name} in '
                                    f'pytest.ini is {defaults[name]!r}')

    for name in sorted(defaults):
        if CSMS_DATA_SETTING.fullmatch(name) and name not in named:
            problems.append(f'pytest.ini: the setting {name} holds data that the CSMS has to have, but '
                            f'docs/csms_setup.yaml does not name it')

    tokens = raw['id_tokens']['list']
    by_id = {}
    for token in tokens:
        key = str(token['id_token']).upper()  # an identifierString, which is case-insensitive
        if key in by_id:
            problems.append(f"id_tokens: {token['id_token']} is listed more than once")
        by_id[key] = token
        if token['type'] == 'ISO14443' and not ISO14443_UID.fullmatch(str(token['id_token'])):
            problems.append(f"id_tokens: {token['id_token']} is of type ISO14443, but not a card UID of 4 or 7 "
                            f"bytes in hexadecimal")
    for token in tokens:
        group = token.get('group')
        if group is None:
            continue
        group_token = by_id.get(str(group).upper())
        if group_token is None:
            problems.append(f"id_tokens: {token['id_token']} is in the group {group}, which is not listed as a "
                            f"token")
        elif group_token['status'] != 'Accepted':
            problems.append(f"id_tokens: the group token {group} has status {group_token['status']}, not Accepted")
    master_passes = [token for token in tokens if token.get('master_pass')]
    if len(master_passes) != 1:
        problems.append(f'id_tokens: {len(master_passes)} tokens have master_pass: true; the tests need one')
    for master_pass in master_passes:
        group = master_pass.get('group')
        if group is None:
            problems.append(f"id_tokens: the master pass {master_pass['id_token']} is in no group")
            continue
        others = [token['id_token'] for token in tokens
                  if token is not master_pass and str(token.get('group', '')).upper() == str(group).upper()]
        if others:
            problems.append(f"id_tokens: {', '.join(others)} share the master pass group {group}, but tokens of "
                            f"that group may not start a transaction (C16.FR.03)")

    station_ids = {station['id'] for station in raw['stations']['list']}
    for tariff in raw['tariffs']['list']:
        for station in tariff['stations']:
            if station not in station_ids:
                problems.append(f'tariffs: {station} is not a listed station')
    return problems


def _with_settings(node, where=''):
    """(where, mapping) for every mapping in the file that has `settings`."""
    if isinstance(node, dict):
        if 'settings' in node:
            label = next((f'{where} {node[key]}' for key in ('id', 'id_token', 'name') if key in node), where)
            yield label.strip(), node
        for key, value in node.items():
            if key != 'settings':
                yield from _with_settings(value, f'{where}.{key}' if where else key)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _with_settings(value, f'{where}[{index}]')


def _as_setting(value):
    """A value of the file as pytest.ini writes it: lists comma-separated, nothing as an empty string."""
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, list):
        return ','.join(_as_setting(item) for item in value)
    return str(value)


def main(argv):
    command = argv[1] if len(argv) > 1 else ''
    if command == 'check':
        problems = check()
        for problem in problems:
            print(problem)
        if problems:
            return 1
        print('docs/csms_setup.yaml agrees with pytest.ini')
        return 0
    if command == 'json':
        json.dump(setup_data(), sys.stdout, indent=2)
        print()
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
