"""Display messages for the tests of OCPP 2.0.1 block O, from the <Configured ...> settings of the test cases
(pytest.ini, "Display messages"): the message that the Manual Actions ask the CSMS to set (the payload of the trigger
API call, with the field names of the OCPP schemas), and the checks of the requests that the CSMS then sends, as
TziChargePoint receives them (dicts with snake_case keys: _set_display_message_data, _get_display_messages_data).

The same as 2.1/display_messages.py, for the 2.0.1 station."""

import os
from datetime import datetime, timedelta

from utils import now_iso

# The configured values of the test cases
MESSAGE_ID = int(os.environ['CONFIGURED_DISPLAY_MESSAGE_ID'])
PRIORITY = os.environ['CONFIGURED_DISPLAY_MESSAGE_PRIORITY']
FORMAT = os.environ['CONFIGURED_DISPLAY_MESSAGE_FORMAT']
STATE = os.environ['CONFIGURED_DISPLAY_MESSAGE_STATE']

# The content of the message
CONTENT = 'TZI OCTT display message'


def date_time_from_now(seconds):
    """An OCPP dateTime `seconds` from now: a startDateTime or endDateTime that is still to come when the CSMS gets
    the message (a fixed date would lie in the past by the time the test runs)."""
    return now_iso(timedelta(seconds=seconds))


def display_message(message_id=MESSAGE_ID, priority=PRIORITY, language=None, **fields):
    """A MessageInfoType as it goes on the wire (the payload of the Manual Action), with <Configured Id>, <Configured
    Priority> and <Configured Format> unless others are given.

    language: the language of the message content (an RFC 5646 tag); None leaves it out.
    fields: other MessageInfoType fields, by their schema names: state (e.g. STATE), startDateTime, endDateTime,
        transactionId, display.
    """
    content = {'format': FORMAT, 'content': CONTENT}
    if language is not None:
        content['language'] = language
    message = {'id': message_id, 'priority': priority, 'message': content}
    message.update(fields)
    return message


def _same_instant(value, expected):
    """Whether two OCPP dateTimes are the same moment, however they are written."""
    def parse(text):
        return datetime.fromisoformat(text.upper().replace('Z', '+00:00'))
    try:
        return parse(value) == parse(expected)
    except (AttributeError, ValueError):
        return False


def validate_message(request, message_id=None, priority=PRIORITY, state=None, format=FORMAT, language=None,
                     start_date_time=None, end_date_time=None, transaction_id=None):
    """The validations of the message of a SetDisplayMessageRequest that the test cases have, against the given values
    (by default <Configured Priority> and <Configured Format>). A value None is not validated. start_date_time and
    end_date_time are compared as moments. `request`: as TziChargePoint._set_display_message_data ({'message': ...})."""
    message = request['message']
    assert message.get('id') is not None, "SetDisplayMessageRequest.message has no id"
    expected_fields = [
        ('id', message.get('id'), message_id),
        ('priority', message.get('priority'), priority),
        ('state', message.get('state'), state),
        ('message.format', (message.get('message') or {}).get('format'), format),
        ('message.language', (message.get('message') or {}).get('language'), language),
        ('transactionId', message.get('transaction_id'), transaction_id),
    ]
    for name, value, expected in expected_fields:
        if expected is not None:
            assert value == expected, f"Expected SetDisplayMessageRequest.message.{name} {expected}, got {value}"
    for name, value, expected in [('startDateTime', message.get('start_date_time'), start_date_time),
                                  ('endDateTime', message.get('end_date_time'), end_date_time)]:
        if expected is not None:
            assert value is not None and _same_instant(value, expected), \
                f"Expected SetDisplayMessageRequest.message.{name} {expected}, got {value}"


def validate_get_display_messages(request, message_id=None, priority=None, state=None):
    """The tool validations of a GetDisplayMessagesRequest: id ([message_id]), priority and state must each have the
    given value, and must be omitted when that is None; requestId is there. `request`: as
    TziChargePoint._get_display_messages_data."""
    assert request.get('request_id') is not None, "GetDisplayMessagesRequest has no requestId"
    fields = [
        ('id', request.get('id'), None if message_id is None else [message_id]),
        ('priority', request.get('priority'), priority),
        ('state', request.get('state'), state),
    ]
    for name, value, expected in fields:
        if expected is None:
            assert value is None, f"GetDisplayMessagesRequest.{name} must be omitted, got {value}"
        else:
            assert value == expected, f"Expected GetDisplayMessagesRequest.{name} {expected}, got {value}"
