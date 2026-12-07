"""Charging profiles for the smart charging tests of OCPP 2.0.1 (block K), from the <Configured ...> settings of the
test cases (pytest.ini, "Smart charging"):

- the charging profiles that the Manual Actions ask the CSMS for (the payloads of the trigger API calls, with the
  field names of the OCPP schemas),
- the checks of the requests that the CSMS then sends, as TziChargePoint receives them (dicts with snake_case keys,
  e.g. _set_charging_profile_data): the general tool rules of all CSMS test cases, the <Configured ...> values, and
  the charging profile requirements of Part 2 (K01),
- the charging profiles that the station reports in a ReportChargingProfilesRequest.

The same as 2.1/smart_charging.py, for the OCPP 2.0.1 messages and the 2.0.1 station."""

import os
from datetime import datetime, timezone

from utils import now_iso

# The configured values of the test cases
CHARGING_PROFILE_ID = int(os.environ['CONFIGURED_CHARGING_PROFILE_ID'])
STACK_LEVEL = int(os.environ['CONFIGURED_STACK_LEVEL'])
CHARGING_PROFILE_PURPOSE = os.environ['CONFIGURED_CHARGING_PROFILE_PURPOSE']
CHARGING_RATE_UNIT = os.environ['CONFIGURED_CHARGING_RATE_UNIT']
DURATION = int(os.environ['CONFIGURED_CHARGING_SCHEDULE_DURATION'])
NUMBER_PHASES = int(os.environ['CONFIGURED_NUMBER_PHASES'])
RECURRENCY_KIND = os.environ['CONFIGURED_RECURRENCY_KIND']
CHARGING_LIMIT_SOURCE = os.environ['CONFIGURED_CHARGING_LIMIT_SOURCE']

# How far a dateTime that a test case gives as "now" may be from the current time, in seconds
CURRENT_TIME_TOLERANCE = 60


def is_now(value, tolerance=CURRENT_TIME_TOLERANCE):
    """Whether an OCPP dateTime is the current date/time, within `tolerance` seconds."""
    moment = datetime.fromisoformat(value.upper().replace('Z', '+00:00'))
    return abs((moment - datetime.now(timezone.utc)).total_seconds()) <= tolerance


def limit_of(amperes, charging_rate_unit=None):
    """A limit of the test cases, given as "6.0 or 6000.0": the first in A, the second in W (<Configured
    chargingRateUnit>, unless another unit is given)."""
    unit = charging_rate_unit or CHARGING_RATE_UNIT
    return float(amperes) if unit == 'A' else amperes * 1000.0


# ─── Manual Action payloads (field names of the schemas) ──────────────────────

def charging_schedule(amperes, start_schedule=True, duration=True, schedule_id=1, **fields):
    """A ChargingScheduleType with one period that starts at 0, with the given limit and <Configured numberPhases>.

    start_schedule: the schedule starts now; False for a Relative charging profile (K01.FR.41).
    duration: <Configured Charging Schedule Duration>; False leaves it out.
    fields: other ChargingScheduleType fields.
    """
    schedule = {'id': schedule_id}
    if start_schedule:
        schedule['startSchedule'] = now_iso()
    if duration:
        schedule['duration'] = DURATION
    schedule['chargingRateUnit'] = CHARGING_RATE_UNIT
    schedule['chargingSchedulePeriod'] = [{
        'startPeriod': 0,
        'limit': limit_of(amperes),
        'numberPhases': NUMBER_PHASES,
    }]
    schedule.update(fields)
    return schedule


def charging_profile(purpose, kind, amperes, profile_id=CHARGING_PROFILE_ID, start_schedule=None, duration=True,
                     schedule=None, **fields):
    """A ChargingProfileType with <Configured chargingProfileId> and <Configured stackLevel>, and one charging
    schedule of one period (charging_schedule).

    profile_id None: no id, the CSMS chooses it.
    start_schedule: by default as the kind of the profile requires (K01.FR.40, K01.FR.41).
    schedule: other ChargingScheduleType fields.
    fields: other ChargingProfileType fields, such as transactionId, recurrencyKind, validFrom or validTo.
    """
    if start_schedule is None:
        start_schedule = kind in ('Absolute', 'Recurring')
    profile = {} if profile_id is None else {'id': profile_id}
    profile.update({
        'stackLevel': STACK_LEVEL,
        'chargingProfilePurpose': purpose,
        'chargingProfileKind': kind,
    })
    profile.update(fields)
    profile['chargingSchedule'] = [
        charging_schedule(amperes, start_schedule=start_schedule, duration=duration, **(schedule or {}))]
    return profile


# ─── Tool validations (snake_case, as the station receives the requests) ─────

def validate_general_rules(profile):
    """The general tool rules of all CSMS test cases for a charging profile of the CSMS (Part 6, "General tool
    rules/validations"):
    - "The list of ChargingSchedulePeriod elements in a chargingSchedule SHALL be ordered by increasing values of
      ChargingSchedulePeriod.startPeriod." (K01.FR.35)
    - "The CSMS SHALL NOT set phaseToUse in a SetChargingProfileRequest when numberPhases is other than 1."
      (K01.FR.19; an omitted numberPhases is 3 on an AC EVSE)
    `profile`: a ChargingProfileType, of a SetChargingProfileRequest or a RequestStartTransactionRequest."""
    for schedule in profile['charging_schedule']:
        periods = schedule['charging_schedule_period']
        starts = [period['start_period'] for period in periods]
        assert all(earlier < later for earlier, later in zip(starts, starts[1:])), \
            f"The chargingSchedulePeriods of chargingSchedule {schedule.get('id')} are not ordered by increasing " \
            f"startPeriod: {starts}"
        for period in periods:
            if period.get('phase_to_use') is not None:
                assert period.get('number_phases') == 1, \
                    f"phaseToUse is set ({period['phase_to_use']}) while numberPhases is " \
                    f"{period.get('number_phases', 'omitted (3)')}, not 1"


def validate_profile(request, evse_id=None, purpose=None, kind=None, stack_level=STACK_LEVEL, profile_id=None,
                     transaction_id=None):
    """The validations of the fields of a SetChargingProfileRequest that the test cases have in common, and the
    general tool rules (validate_general_rules). `request`: {'evse_id', 'charging_profile'}, as
    TziChargePoint._set_charging_profile_data. A value None is not validated; stack_level is <Configured stackLevel>
    by default."""
    profile = request['charging_profile']
    if evse_id is not None:
        assert request['evse_id'] == evse_id, \
            f"Expected SetChargingProfileRequest.evseId {evse_id}, got {request['evse_id']}"
    if profile_id is not None:
        assert profile.get('id') == profile_id, f"Expected chargingProfile.id {profile_id}, got {profile.get('id')}"
    if stack_level is not None:
        assert profile.get('stack_level') == stack_level, \
            f"Expected chargingProfile.stackLevel {stack_level}, got {profile.get('stack_level')}"
    if purpose is not None:
        assert profile.get('charging_profile_purpose') == purpose, \
            f"Expected chargingProfile.chargingProfilePurpose {purpose}, got {profile.get('charging_profile_purpose')}"
    if kind is not None:
        kinds = (kind,) if isinstance(kind, str) else tuple(kind)
        assert profile.get('charging_profile_kind') in kinds, \
            f"Expected chargingProfile.chargingProfileKind {' or '.join(kinds)}, " \
            f"got {profile.get('charging_profile_kind')}"
    if transaction_id is not None:
        assert profile.get('transaction_id') == transaction_id, \
            f"Expected chargingProfile.transactionId {transaction_id}, got {profile.get('transaction_id')}"
    validate_general_rules(profile)


def validate_schedule(schedule, amperes=None, start_schedule=None, duration=None,
                      charging_rate_unit=CHARGING_RATE_UNIT, number_phases=True):
    """The validations of a chargingSchedule of the test cases.

    amperes: chargingSchedulePeriod[0].startPeriod 0 and .limit <amperes>.0 (A) or <amperes>000.0 (W), and with
        number_phases its numberPhases (validate_number_phases).
    start_schedule: 'now', True (not omitted) or False (must be omitted); None: not validated.
    duration: True for <Configured Charging Schedule Duration>; None: not validated.
    charging_rate_unit: <Configured chargingRateUnit> by default; None: not validated.
    """
    if charging_rate_unit is not None:
        assert schedule.get('charging_rate_unit') == charging_rate_unit, \
            f"Expected chargingSchedule.chargingRateUnit {charging_rate_unit}, got {schedule.get('charging_rate_unit')}"
    value = schedule.get('start_schedule')
    if start_schedule == 'now':
        assert value is not None and is_now(value), f"Expected chargingSchedule.startSchedule now, got {value}"
    elif start_schedule is True:
        assert value is not None, "chargingSchedule.startSchedule must NOT be omitted"
    elif start_schedule is False:
        assert value is None, f"chargingSchedule.startSchedule must be omitted, got {value}"
    if duration:
        assert schedule.get('duration') == DURATION, \
            f"Expected chargingSchedule.duration {DURATION}, got {schedule.get('duration')}"
    if amperes is not None:
        period = schedule['charging_schedule_period'][0]
        assert period['start_period'] == 0, \
            f"Expected chargingSchedulePeriod.startPeriod 0, got {period['start_period']}"
        expected = limit_of(amperes, schedule.get('charging_rate_unit'))
        assert period['limit'] == expected, \
            f"Expected chargingSchedulePeriod.limit {float(amperes)} (A) or {amperes * 1000.0} (W), " \
            f"got {period['limit']} {schedule.get('charging_rate_unit')}"
        if number_phases:
            validate_number_phases(period)


def validate_number_phases(period):
    """chargingSchedulePeriod.numberPhases <Configured numberPhases> where <Configured numberPhases> not 3 OR
    <Configured numberPhases> or <omit> where <Configured numberPhases> 3."""
    allowed = (NUMBER_PHASES, None) if NUMBER_PHASES == 3 else (NUMBER_PHASES,)
    assert period.get('number_phases') in allowed, \
        f"Expected chargingSchedulePeriod.numberPhases {NUMBER_PHASES}{' or omitted' if NUMBER_PHASES == 3 else ''}, " \
        f"got {period.get('number_phases')}"


def validate_validity(profile, duration=DURATION):
    """chargingProfile.validFrom now AND chargingProfile.validTo now + <Configured Charging Schedule Duration>."""
    valid_from, valid_to = profile.get('valid_from'), profile.get('valid_to')
    assert valid_from is not None and is_now(valid_from), f"Expected chargingProfile.validFrom now, got {valid_from}"
    assert valid_to is not None, "chargingProfile.validTo must not be omitted"
    remaining = (datetime.fromisoformat(valid_to.upper().replace('Z', '+00:00'))
                 - datetime.now(timezone.utc)).total_seconds()
    assert abs(remaining - duration) <= CURRENT_TIME_TOLERANCE, \
        f"Expected chargingProfile.validTo now + {duration} s, got {valid_to}"


def validate_start_schedule_for_kind(profile):
    """If chargingProfileKind is Absolute or Recurring then chargingSchedule.startSchedule must NOT be omitted
    (K01.FR.40); if it is Relative then startSchedule must be omitted (K01.FR.41)."""
    kind = profile.get('charging_profile_kind')
    for schedule in profile['charging_schedule']:
        if kind == 'Relative':
            assert schedule.get('start_schedule') is None, \
                f"chargingSchedule.startSchedule must be omitted in a Relative charging profile (K01.FR.41), " \
                f"got {schedule.get('start_schedule')}"
        elif kind in ('Absolute', 'Recurring'):
            assert schedule.get('start_schedule') is not None, \
                f"chargingSchedule.startSchedule must NOT be omitted in a {kind} charging profile (K01.FR.40)"


def validate_recurrency_kind(profile, recurrency_kind=None):
    """If chargingProfileKind is Recurring then recurrencyKind must NOT be omitted (and be `recurrency_kind` when
    given, e.g. <Configured recurrencyKind>, RECURRENCY_KIND), else it must be omitted."""
    value = profile.get('recurrency_kind')
    if profile.get('charging_profile_kind') == 'Recurring':
        assert value is not None, "chargingProfile.recurrencyKind must NOT be omitted in a Recurring charging profile"
        if recurrency_kind is not None:
            assert value == recurrency_kind, f"Expected chargingProfile.recurrencyKind {recurrency_kind}, got {value}"
    else:
        assert value is None, \
            f"chargingProfile.recurrencyKind must be omitted in a {profile.get('charging_profile_kind')} " \
            f"charging profile, got {value}"


def validate_part_2_requirements(profile, evse_id=None, in_request_start_transaction=False):
    """"The received Charging Profile must comply with the requirements defined at part 2 specification": the
    requirements of use case K01 that a CSMS follows for a charging profile, for a transaction that does not use ISO
    15118 (K01.FR.34). Includes the general tool rules (validate_general_rules).

    evse_id: the evseId of the SetChargingProfileRequest.
    in_request_start_transaction: the profile of a RequestStartTransactionRequest, which has no transactionId (K05).
    """
    purpose, kind = profile.get('charging_profile_purpose'), profile.get('charging_profile_kind')
    assert purpose != 'ChargingStationExternalConstraints', \
        "K01.FR.22: a CSMS does not send a charging profile with purpose ChargingStationExternalConstraints"
    if purpose == 'TxProfile':
        if in_request_start_transaction:
            assert profile.get('transaction_id') is None, \
                f"K05: the TxProfile of a RequestStartTransactionRequest has no transactionId, " \
                f"got {profile.get('transaction_id')}"
        else:
            assert profile.get('transaction_id') is not None, "K01.FR.03: a TxProfile has a transactionId"
        assert evse_id is None or evse_id > 0, f"K01.FR.16: a TxProfile is only used with evseId > 0, got {evse_id}"
    if purpose == 'ChargingStationMaxProfile':
        assert kind != 'Relative', "K01.FR.38: a ChargingStationMaxProfile is not Relative"
    assert len(profile['charging_schedule']) == 1, \
        f"K01.FR.34: one chargingSchedule, got {len(profile['charging_schedule'])}"
    validate_start_schedule_for_kind(profile)
    validate_recurrency_kind(profile)
    for schedule in profile['charging_schedule']:
        first = schedule['charging_schedule_period'][0]['start_period']
        assert first == 0, f"K01.FR.31: the startPeriod of the first chargingSchedulePeriod is 0, got {first}"
    validate_general_rules(profile)


def validate_get_charging_profiles(request, evse_id=None, purpose=None, stack_level=None, charging_limit_source=None,
                                   profile_id=None):
    """The tool validations of a GetChargingProfilesRequest: the evseId and each field of chargingProfile (the
    ChargingProfileCriterionType) must have the given value, and must be omitted when that is None. `request`: as
    received, with keys request_id, evse_id and charging_profile."""
    criterion = request['charging_profile']
    fields = [
        ('evseId', request.get('evse_id'), evse_id),
        ('chargingProfile.chargingProfilePurpose', criterion.get('charging_profile_purpose'), purpose),
        ('chargingProfile.stackLevel', criterion.get('stack_level'), stack_level),
        ('chargingProfile.chargingLimitSource', criterion.get('charging_limit_source'),
         None if charging_limit_source is None else [charging_limit_source]),
        ('chargingProfile.chargingProfileId', criterion.get('charging_profile_id'),
         None if profile_id is None else [profile_id]),
    ]
    for name, value, expected in fields:
        if expected is None:
            assert value is None, f"GetChargingProfilesRequest.{name} must be omitted, got {value}"
        else:
            assert value == expected, f"Expected GetChargingProfilesRequest.{name} {expected}, got {value}"


# ─── Profiles that the station reports (K09) ─────────────────────────────────

def reported_charging_profile(criterion=None, profile_id=CHARGING_PROFILE_ID, purpose=CHARGING_PROFILE_PURPOSE,
                              stack_level=STACK_LEVEL, amperes=6, **fields):
    """A charging profile that the station has installed, for its ReportChargingProfilesRequest (snake_case, as the
    station sends it). It matches what the CSMS asked for: the chargingProfilePurpose, stackLevel and (first)
    chargingProfileId of `criterion`, the chargingProfile of the GetChargingProfilesRequest, as received: the
    station reports the profiles "that match all fields in chargingProfile" (K09.FR.04-06). The other values are the
    given ones. It is Absolute, so its schedule has a
    startSchedule (K01.FR.40). fields: other ChargingProfileType fields."""
    criterion = criterion or {}
    if criterion.get('charging_profile_purpose') is not None:
        purpose = criterion['charging_profile_purpose']
    if criterion.get('stack_level') is not None:
        stack_level = criterion['stack_level']
    if criterion.get('charging_profile_id'):
        profile_id = criterion['charging_profile_id'][0]
    profile = {
        'id': profile_id,
        'stack_level': stack_level,
        'charging_profile_purpose': purpose,
        'charging_profile_kind': 'Absolute',
        'charging_schedule': [{
            'id': 1,
            'start_schedule': now_iso(),
            'charging_rate_unit': CHARGING_RATE_UNIT,
            'charging_schedule_period': [{'start_period': 0, 'limit': limit_of(amperes)}],
        }],
    }
    profile.update(fields)
    return profile
