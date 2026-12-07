import asyncio
import dataclasses
import itertools
import json
import os
from typing import List
import logging
import sys

from ocpp.charge_point import remove_nones, serialize_as_dict, snake_to_camel_case
from ocpp.messages import Call, validate_payload
from ocpp.routing import after, on
from ocpp.v201 import call, call_result
from ocpp.v201 import ChargePoint
from ocpp.v201.datatypes import (
    EventDataType, StatusInfoType
)
from ocpp.v201.call import TransactionEvent, ClearCache, Authorize
from ocpp.v201.enums import (
    Action, SetVariableStatusEnumType, TriggerMessageStatusEnumType,
    CertificateSignedStatusEnumType, GenericStatusEnumType,
    GetVariableStatusEnumType,
    GenericDeviceModelStatusEnumType, ResetStatusEnumType,
    ClearCacheStatusEnumType as ClearCacheStatusType,
    SendLocalListStatusEnumType,
    RequestStartStopStatusEnumType,
    UnlockStatusEnumType,
    ChangeAvailabilityStatusEnumType,
    ReserveNowStatusEnumType,
    CancelReservationStatusEnumType,
    UpdateFirmwareStatusEnumType,
    UnpublishFirmwareStatusEnumType,
    InstallCertificateStatusEnumType,
    GetInstalledCertificateStatusEnumType,
    DeleteCertificateStatusEnumType,
    SetNetworkProfileStatusEnumType,
    ChargingProfileStatusEnumType,
    ClearChargingProfileStatusEnumType,
    GetChargingProfileStatusEnumType,
    SetMonitoringStatusEnumType,
    ClearMonitoringStatusEnumType,
    LogStatusEnumType,
    CustomerInformationStatusEnumType,
    DisplayMessageStatusEnumType,
    GetDisplayMessagesStatusEnumType,
    ClearMessageStatusEnumType,
)

from utils import (
    StationConnection, StopsWhenQuiet, finish_manual_action, now_iso, station_serial_number, station_transactions,
)

# The station hardware of the test cases (pytest.ini): <Configured evseId>, <Configured connectorId> and the number of
# EVSEs, each with one connector.
CONFIGURED_EVSE_ID = int(os.environ.get('CONFIGURED_EVSE_ID', '1'))
CONFIGURED_CONNECTOR_ID = int(os.environ.get('CONFIGURED_CONNECTOR_ID', '1'))
CONFIGURED_NUMBER_OF_EVSES = int(os.environ.get('CONFIGURED_NUMBER_OF_EVSES', '1'))

# The configuration variables of the general pre-conditions of the CSMS test cases (Part 6, "General pre
# conditions"), with the values they define, by "<component.name>.<variable.name>": what the station answers when
# the CSMS reads them. The names are those of Part 2, "Referenced Components and Variables": AuthEnabled is the
# variable Enabled of AuthCtrlr, AlignedDataSendDuringIdle the variable SendDuringIdle of AlignedDataCtrlr.
GENERAL_PRECONDITION_VARIABLES = {
    'TxCtrlr.TxStartPoint': 'EVConnected,Authorized',
    'TxCtrlr.TxStopPoint': 'EVConnected',
    'AuthCtrlr.Enabled': 'true',
    'AuthCtrlr.AuthorizeRemoteStart': 'false',
    'SecurityCtrlr.AdditionalRootCertificateCheck': 'false',
    'ChargingStation.AllowNewSessionsPendingFirmwareUpdate': 'false',
    'AlignedDataCtrlr.SendDuringIdle': 'false',
}

# What a station remembers across a reboot, by station ID: the reason of its next BootNotificationRequest after a
# ResetRequest of the CSMS. A test that reconnects after the reset makes a new TziChargePoint for the same station,
# so it is kept here; forget_reboots() clears it at the end of every test (conftest.py).
_reboot_reasons = {}


def forget_reboots():
    """Forgets the resets that the stations accepted: called at the end of every test, so that a reset that one
    test leaves pending does not give the next test's boot its reason."""
    _reboot_reasons.clear()


_MSG_TYPE_NAMES = {2: 'CALL', 3: 'CALL_RESULT', 4: 'CALL_ERROR'}
_LOG_MESSAGES = '--log-messages' in sys.argv

# Dedicated logger for OCPP message tracing — writes directly to /dev/tty
# so pytest's fd-level capture never swallows the messages.
if _LOG_MESSAGES:
    _tty = open('/dev/tty', 'w')
    _msg_logger = logging.getLogger('ocpp.messages')
    _msg_logger.propagate = False
    _msg_handler = logging.StreamHandler(_tty)
    _msg_handler.setFormatter(logging.Formatter('%(message)s'))
    _msg_logger.addHandler(_msg_handler)
    _msg_logger.setLevel(logging.DEBUG)


class AttributeDict(dict):
    """Dict subclass that supports attribute-style access on nested dicts.
    Allows both d['key'] and d.key access patterns.
    """
    def __getattr__(self, key):
        try:
            value = self[key]
            if isinstance(value, dict) and not isinstance(value, AttributeDict):
                return AttributeDict(value)
            return value
        except KeyError:
            raise AttributeError(key)


def _wrap_dicts(obj):
    """Convert plain dict fields in a dataclass response to AttributeDict
    so tests can use both dict-style and attribute-style access."""
    if not dataclasses.is_dataclass(obj) or isinstance(obj, type):
        return obj
    for field in dataclasses.fields(obj):
        value = getattr(obj, field.name)
        if isinstance(value, dict) and not isinstance(value, AttributeDict):
            setattr(obj, field.name, AttributeDict(value))
    return obj


def _transaction_id(request):
    """The transactionId of a transaction-related request (the transactionInfo of a TransactionEventRequest), or
    None."""
    info = getattr(request, 'transaction_info', None)
    if isinstance(info, dict):
        return info.get('transaction_id', info.get('transactionId'))
    return getattr(info, 'transaction_id', None)


class TziChargePoint(StopsWhenQuiet, ChargePoint):
    seq_no = 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # At the end of a test, the connection reports the connectors that the test left in another status as Available, with
        # the requests of this station's builders (connector_status_requests)
        if isinstance(self._connection, StationConnection):
            self._connection.station = self
        self._pending_signals = []
        # NotifyEventRequest: the seqNo of the next message, which counts from 0 per sequence of messages (a report
        # split over messages with tbc), and the eventId of the next event
        self._notify_event_seq_no = 0
        self._event_ids = itertools.count(1)
        # The ids that the station gives the monitors it accepts (SetVariableMonitoringResponse)
        self._monitor_ids = itertools.count(1)
        # The requestId of the firmware update that the station carries out: the last UpdateFirmwareRequest it
        # accepted (FirmwareStatusNotificationRequest.requestId). _firmware_update_calls: message ID of an
        # UpdateFirmwareRequest that is being answered -> its requestId.
        self.firmware_update_request_id = None
        self._firmware_update_calls = {}
        # SetChargingProfileRequests of the CSMS, oldest first (on_set_charging_profile)
        self._set_charging_profile_requests = []
        self._received_set_variables = asyncio.Event()
        self._received_trigger_message = asyncio.Event()
        self._received_certificate_signed = asyncio.Event()
        self._set_variables_data = None
        self._trigger_message_data = None
        self._certificate_signed_data = None
        self._set_variables_response_status = SetVariableStatusEnumType.accepted
        self._certificate_signed_response_status = CertificateSignedStatusEnumType.accepted
        self._received_get_variables = asyncio.Event()
        self._received_get_base_report = asyncio.Event()
        self._received_get_report = asyncio.Event()
        self._received_reset = asyncio.Event()
        self._get_variables_data = None
        self._get_base_report_data = None
        self._get_report_data = None
        self._reset_data = None
        self._get_variables_values = {}
        self._reset_response_status = ResetStatusEnumType.accepted
        self._get_report_response_status = GenericDeviceModelStatusEnumType.accepted
        self._received_clear_cache = asyncio.Event()
        self._clear_cache_response_status = ClearCacheStatusType.accepted
        self._received_send_local_list = asyncio.Event()
        self._received_get_local_list_version = asyncio.Event()
        self._send_local_list_data = None
        self._send_local_list_response_status = SendLocalListStatusEnumType.accepted
        self._local_list_version = 1
        self._received_request_start_transaction = asyncio.Event()
        self._request_start_transaction_data = None
        self._request_start_transaction_response_status = RequestStartStopStatusEnumType.accepted
        self._request_start_transaction_response_transaction_id = None
        self._received_request_stop_transaction = asyncio.Event()
        self._request_stop_transaction_data = None
        self._request_stop_transaction_response_status = RequestStartStopStatusEnumType.accepted
        self._received_get_transaction_status = asyncio.Event()
        self._get_transaction_status_data = None
        # The transaction-related requests that the station has queued and not delivered yet, oldest first: those it
        # queued while it was offline (queue_transaction_message), until it has sent them (call). The station answers
        # a GetTransactionStatusRequest from them (on_get_transaction_status).
        self._queued_transaction_messages = []
        self._received_unlock_connector = asyncio.Event()
        self._unlock_connector_data = None
        self._unlock_connector_response_status = UnlockStatusEnumType.unlocked
        self._trigger_message_response_status = TriggerMessageStatusEnumType.accepted
        self._trigger_message_evse = None
        self._received_change_availability = asyncio.Event()
        self._change_availability_data = None
        self._change_availability_response_status = ChangeAvailabilityStatusEnumType.accepted
        self._received_reserve_now = asyncio.Event()
        self._reserve_now_data = None
        self._reserve_now_response_status = ReserveNowStatusEnumType.accepted
        self._received_cancel_reservation = asyncio.Event()
        self._cancel_reservation_data = None
        self._cancel_reservation_response_status = CancelReservationStatusEnumType.accepted
        self._received_update_firmware = asyncio.Event()
        self._update_firmware_data = None
        self._update_firmware_response_status = UpdateFirmwareStatusEnumType.accepted
        self._received_publish_firmware = asyncio.Event()
        self._publish_firmware_data = None
        self._publish_firmware_response_status = GenericStatusEnumType.accepted
        self._received_unpublish_firmware = asyncio.Event()
        self._unpublish_firmware_data = None
        self._unpublish_firmware_response_status = UnpublishFirmwareStatusEnumType.unpublished
        self._received_cost_updated = asyncio.Event()
        self._cost_updated_data = None
        self._received_install_certificate = asyncio.Event()
        self._install_certificate_data = None
        self._install_certificate_response_status = InstallCertificateStatusEnumType.accepted
        self._received_get_installed_certificate_ids = asyncio.Event()
        self._get_installed_certificate_ids_data = None
        self._get_installed_certificate_ids_response_status = GetInstalledCertificateStatusEnumType.accepted
        self._get_installed_certificate_ids_response_chain = None
        self._received_delete_certificate = asyncio.Event()
        self._delete_certificate_data = None
        self._delete_certificate_response_status = DeleteCertificateStatusEnumType.accepted
        self._received_set_network_profile = asyncio.Event()
        self._set_network_profile_data = None
        self._set_network_profile_response_status = SetNetworkProfileStatusEnumType.accepted
        self._received_set_charging_profile = asyncio.Event()
        self._set_charging_profile_data = None
        self._set_charging_profile_response_status = ChargingProfileStatusEnumType.accepted
        self._received_clear_charging_profile = asyncio.Event()
        self._clear_charging_profile_data = None
        self._clear_charging_profile_response_status = ClearChargingProfileStatusEnumType.accepted
        self._received_get_charging_profiles = asyncio.Event()
        self._get_charging_profiles_data = None
        self._get_charging_profiles_response_status = GetChargingProfileStatusEnumType.accepted
        self._received_get_composite_schedule = asyncio.Event()
        self._get_composite_schedule_data = None
        self._get_composite_schedule_response_status = GenericStatusEnumType.accepted
        self._get_composite_schedule_response_schedule = None
        self._received_get_monitoring_report = asyncio.Event()
        self._get_monitoring_report_data = None
        self._get_monitoring_report_response_status = GenericDeviceModelStatusEnumType.accepted
        self._received_set_monitoring_base = asyncio.Event()
        self._set_monitoring_base_data = None
        self._set_monitoring_base_response_status = GenericDeviceModelStatusEnumType.accepted
        self._received_set_variable_monitoring = asyncio.Event()
        self._set_variable_monitoring_data = None
        self._set_variable_monitoring_response_results = None
        self._received_set_monitoring_level = asyncio.Event()
        self._set_monitoring_level_data = None
        self._set_monitoring_level_response_status = GenericStatusEnumType.accepted
        self._received_clear_variable_monitoring = asyncio.Event()
        self._clear_variable_monitoring_data = None
        self._clear_variable_monitoring_requests = []
        self._clear_variable_monitoring_response_status = ClearMonitoringStatusEnumType.accepted
        self._received_customer_information = asyncio.Event()
        self._customer_information_data = None
        self._customer_information_response_status = CustomerInformationStatusEnumType.accepted
        self._received_get_log = asyncio.Event()
        self._get_log_data = None
        self._get_log_response_status = LogStatusEnumType.accepted
        self._received_set_display_message = asyncio.Event()
        self._set_display_message_data = None
        self._set_display_message_response_status = DisplayMessageStatusEnumType.accepted
        self._received_get_display_messages = asyncio.Event()
        self._get_display_messages_data = None
        self._get_display_messages_response_status = GetDisplayMessagesStatusEnumType.accepted
        self._received_clear_display_message = asyncio.Event()
        self._clear_display_message_data = None
        self._clear_display_message_response_status = ClearMessageStatusEnumType.accepted

    def next_seq_no(self):
        self.seq_no += 1
        return self.seq_no

    async def call(self, payload, suppress=False, unique_id=None, skip_schema_validation=True):
        """Sends a request of the station and returns the CSMS's response. The request is first validated against
        its OCPP 2.0.1 JSON schema ("All messages shall comply with the OCPP 2.0.1 schemas", Part 6 conventions):
        a request that does not comply raises an OCPP error here, before it is sent. skip_schema_validation=False
        also validates the CSMS's response, as the ocpp library does. A queued transaction-related request
        (queue_transaction_message) has been delivered once the CSMS has answered it."""
        await self._validate_own_request(payload)
        response = await super().call(
            payload, suppress=suppress, unique_id=unique_id,
            skip_schema_validation=skip_schema_validation,
        )
        self._queued_transaction_messages = [queued for queued in self._queued_transaction_messages
                                             if queued is not payload]
        return _wrap_dicts(response)

    async def _validate_own_request(self, payload):
        """Validates a request of the station against its OCPP 2.0.1 JSON schema, as ChargePoint.call does with
        skip_schema_validation=False (the schemas of the ocpp library, which are the official ones)."""
        request = Call(unique_id='validation', action=payload.__class__.__name__,
                       payload=remove_nones(snake_to_camel_case(serialize_as_dict(payload))))
        await validate_payload(request, self._ocpp_version)

    def _format_ocpp_message(self, direction, raw_msg):
        """Format an OCPP message for logging."""
        try:
            msg = json.loads(raw_msg)
        except (json.JSONDecodeError, TypeError):
            return f"{direction} {raw_msg}"

        msg_type_id = msg[0]
        msg_type = _MSG_TYPE_NAMES.get(msg_type_id, f'UNKNOWN({msg_type_id})')
        unique_id = msg[1]

        if msg_type_id == 2:  # CALL
            action = msg[2]
            payload = msg[3]
            header = f"{direction} [{msg_type}] {action} (id={unique_id})"
        elif msg_type_id == 3:  # CALL_RESULT
            payload = msg[2]
            header = f"{direction} [{msg_type}] (id={unique_id})"
        elif msg_type_id == 4:  # CALL_ERROR
            error_code = msg[2]
            error_desc = msg[3]
            payload = msg[4] if len(msg) > 4 else {}
            header = f"{direction} [{msg_type}] {error_code}: {error_desc} (id={unique_id})"
        else:
            header = f"{direction} [{msg_type}] (id={unique_id})"
            payload = msg[2:]

        formatted_payload = json.dumps(payload, indent=2)
        return f"{header}\n{formatted_payload}"

    async def _send(self, message):
        if _LOG_MESSAGES:
            _msg_logger.info(self._format_ocpp_message("\nCP  >>>", message))
        await self._connection.send(message)
        if self._is_call_error(message):
            # The ocpp library runs no @after handler for a CALLERROR answer: the signals of the handler that
            # raised it are set here, now that the answer has been sent.
            self.release_signals()
        self._note_firmware_update_answer(message)

    @staticmethod
    def _is_call_error(message):
        try:
            return json.loads(message)[0] == 4  # OCPP-J MessageTypeId of a CALLERROR
        except (ValueError, TypeError, IndexError, KeyError):
            return False

    async def _handle_call(self, msg):
        if msg.action == Action.update_firmware and isinstance(msg.payload, dict):
            self._firmware_update_calls[msg.unique_id] = msg.payload.get('requestId')
        return await super()._handle_call(msg)

    def _note_firmware_update_answer(self, message):
        """When the station has accepted an UpdateFirmwareRequest (status Accepted, or AcceptedCanceled for an update
        that replaces the one in progress), that update is the one it carries out: its
        FirmwareStatusNotificationRequests carry the update's requestId. Whichever handler answered: test subclasses
        have handlers of their own."""
        if not self._firmware_update_calls:
            return
        try:
            parsed = json.loads(message)
        except (ValueError, TypeError):
            return
        if not isinstance(parsed, list) or len(parsed) < 3 or parsed[1] not in self._firmware_update_calls:
            return
        request_id = self._firmware_update_calls.pop(parsed[1])
        accepted = parsed[0] == 3 and isinstance(parsed[2], dict) and parsed[2].get('status') in (
            'Accepted', 'AcceptedCanceled')
        if accepted:
            self.firmware_update_request_id = request_id

    async def route_message(self, raw_msg):
        if _LOG_MESSAGES:
            _msg_logger.info(self._format_ocpp_message("\nCSMS >>>", raw_msg))
        await super().route_message(raw_msg)

    async def start(self):
        try:
            await super().start()
        except asyncio.CancelledError:
            connection = getattr(self, "_connection", None)
            if connection is not None:
                try:
                    await connection.close(reason="Normal closure")
                except Exception:
                    # Ignore close-time errors while handling cancellation.
                    pass
            raise

    async def drain_post_boot(self, delay=1.0):
        """Wait for CSMS post-boot initialization messages to arrive, then clear
        all event flags and captured data so tests only see their own triggered
        messages.  The CSMS may send SetVariables (tariff config), ReserveNow
        (active reservations), GetTransactionStatus, etc. after accepting a boot.
        """
        await asyncio.sleep(delay)
        for attr in list(vars(self)):
            if attr.startswith('_received_') and isinstance(getattr(self, attr), asyncio.Event):
                getattr(self, attr).clear()
            elif attr.endswith('_data') and attr.startswith('_') and not callable(getattr(self, attr)):
                setattr(self, attr, None)

    def security_profile(self):
        """The security profile of the station's connection: 1 without TLS, 2 with TLS and Basic Auth, 3 with TLS and
        no Basic Auth (the station authenticates with its client certificate)."""
        connection = getattr(self, '_connection', None)
        transport = getattr(connection, 'transport', None)
        if transport is None or transport.get_extra_info('ssl_object') is None:
            return 1
        headers = getattr(connection, 'request_headers', None) or {}
        return 2 if 'Authorization' in headers else 3

    async def send_boot_notification(self, drain=True, reason=None, serial_number=None):
        """Sends a BootNotificationRequest with the station's model and vendorName.

        reason: by default the reason of this boot, which the station SHALL indicate (B01.FR.09): RemoteReset after a
        ResetRequest of the CSMS that the station accepted, ScheduledReset after one it scheduled (on_reset), and
        PowerUp otherwise.
        serial_number: by default, on a security profile 3 connection, the station's serial number: the CN of its
        client certificate (utils.station_serial_number()), which the CSMS checks against the certificate (B01.FR.11,
        B01.FR.12); none on the other profiles.
        drain: after an Accepted boot, wait for the CSMS's post-boot requests and forget them (drain_post_boot)."""
        if reason is None:
            reason = _reboot_reasons.get(self.id, 'PowerUp')
        if serial_number is None and self.security_profile() == 3:
            serial_number = station_serial_number()
        charging_station = {'model': 'CP Model 1.0', 'vendor_name': 'tzi.app'}
        if serial_number is not None:
            charging_station['serial_number'] = serial_number
        response = await self.call(call.BootNotification(charging_station=charging_station, reason=reason))
        if hasattr(response, 'status') and response.status == 'Accepted':
            _reboot_reasons.pop(self.id, None)
            if drain:
                await self.drain_post_boot()
        return response

    async def send_boot_notification_with_serial(self, serial_number, drain=True):
        return await self.send_boot_notification(drain=drain, serial_number=serial_number)

    @staticmethod
    def status_notification(connector_id, status, evse_id=None):
        """A StatusNotificationRequest for a connector of an EVSE, by default of <Configured evseId>, now."""
        return call.StatusNotification(
            timestamp=now_iso(),
            connector_id=connector_id,
            evse_id=CONFIGURED_EVSE_ID if evse_id is None else evse_id,
            connector_status=status,
        )

    async def send_status_notification(self, connector_id, status, evse_id=None):
        """Sends a StatusNotificationRequest for a connector of an EVSE, by default of <Configured evseId>."""
        evse_id = CONFIGURED_EVSE_ID if evse_id is None else evse_id
        logging.info(f"Sending StatusNotification for evse {evse_id} connector {connector_id} with status {status}...")
        return await self.call(self.status_notification(connector_id, status, evse_id))

    def notify_event(self, data: List[EventDataType], tbc=False, seq_no=None):
        """A NotifyEventRequest with these events. Its seqNo counts from 0 per sequence of messages: a
        NotifyEventRequest that is not the continuation of an earlier one (tbc true) has seqNo 0 ("First message
        starts at 0"), and each continuation the next number. seq_no: another seqNo for this message."""
        if seq_no is None:
            seq_no = self._notify_event_seq_no
        self._notify_event_seq_no = seq_no + 1 if tbc else 0
        return call.NotifyEvent(generated_at=now_iso(), seq_no=seq_no, event_data=data, tbc=tbc or None)

    async def send_notify_event(self, data: List[EventDataType], tbc=False, seq_no=None):
        """Sends a NotifyEventRequest with these events (notify_event, which gives its seqNo)."""
        return await self.call(self.notify_event(data, tbc=tbc, seq_no=seq_no))

    def next_event_id(self):
        """A new eventId for an event of a NotifyEventRequest."""
        return next(self._event_ids)

    def availability_event(self, status, evse_id=None, connector_id=None):
        """The event of a change of a connector's AvailabilityState, for a NotifyEventRequest: trigger Delta,
        actualValue <status>, component Connector with the EVSE and connector it is (evse.id, evse.connectorId:
        E02.FR.05, G01), variable AvailabilityState, raised by the station itself (HardWiredNotification), now.
        status: a ConnectorStatusEnumType value, which is also a value of AvailabilityState."""
        return {
            'event_id': self.next_event_id(),
            'timestamp': now_iso(),
            'trigger': 'Delta',
            'actual_value': str(getattr(status, 'value', status)),
            'event_notification_type': 'HardWiredNotification',
            'component': {
                'name': 'Connector',
                'evse': {
                    'id': CONFIGURED_EVSE_ID if evse_id is None else evse_id,
                    'connector_id': CONFIGURED_CONNECTOR_ID if connector_id is None else connector_id,
                },
            },
            'variable': {'name': 'AvailabilityState'},
        }

    async def send_connector_status(self, status, evse_id=None, connector_id=None, status_notification=True):
        """Notifies the CSMS about the state of a connector, by default <Configured connectorId> of <Configured
        evseId>, with both messages that the test cases have for it:
            StatusNotificationRequest - connectorStatus <status>
            NotifyEventRequest - trigger Delta, actualValue <status>, component.name Connector,
                                 variable.name AvailabilityState (availability_event)
        status_notification=False sends the NotifyEventRequest only."""
        evse_id = CONFIGURED_EVSE_ID if evse_id is None else evse_id
        connector_id = CONFIGURED_CONNECTOR_ID if connector_id is None else connector_id
        if status_notification:
            await self.send_status_notification(connector_id, status, evse_id=evse_id)
        await self.send_notify_event([self.availability_event(status, evse_id, connector_id)])

    async def send_all_connectors_status(self, status='Available', other_status=None):
        """Notifies the CSMS about the current state of all connectors: <Configured connectorId> of each EVSE
        1..CONFIGURED_NUMBER_OF_EVSES (send_connector_status). other_status: {evse_id: status} for the EVSEs whose
        connector is in another state."""
        for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1):
            await self.send_connector_status((other_status or {}).get(evse_id, status), evse_id=evse_id)

    async def connector_status_requests(self, status, evse_id, connector_id):
        """The requests with which the station notifies the CSMS about the state of a connector, as
        send_connector_status sends them (StatusNotificationRequest, NotifyEventRequest of availability_event), each
        as (action, payload) in OCPP-J form, validated against its schema. utils.StationConnection sends them with
        status Available at the end of a test, for each connector that the test left in another status than Available."""
        requests = []
        for payload in (self.status_notification(connector_id, status, evse_id),
                        self.notify_event([self.availability_event(status, evse_id, connector_id)])):
            await self._validate_own_request(payload)
            requests.append((payload.__class__.__name__,
                             remove_nones(snake_to_camel_case(serialize_as_dict(payload)))))
        return requests

    def rebooting(self):
        """Whether the station has accepted a ResetRequest of the whole station and not booted since: it then closes
        its connection to reboot, and an EV that is plugged in stays connected (utils.StationConnection reports no
        connector Available then)."""
        return self.id in _reboot_reasons

    async def send_authorization_request(self, id_token, token_type, skip_schema_validation=False):
        payload = call.Authorize(id_token=dict(id_token=id_token, type=token_type))
        response = await self.call(payload, skip_schema_validation=skip_schema_validation)
        return response

    async def send_authorization_request_with_iso15118(self, id_token, token_type,
                                                        iso15118_certificate_hash_data=None,
                                                        certificate=None):
        """Send an AuthorizeRequest with optional ISO 15118 certificate data.

        Args:
            id_token: The idToken value (eMAID)
            token_type: The idToken type (e.g. eMAID)
            iso15118_certificate_hash_data: List of OCSPRequestDataType for local cert validation
            certificate: PEM-encoded contract certificate for central cert validation
        """
        from ocpp.v201.datatypes import IdTokenType
        payload = Authorize(
            id_token=IdTokenType(id_token=id_token, type=token_type),
            iso15118_certificate_hash_data=iso15118_certificate_hash_data,
            certificate=certificate,
        )
        response = await self.call(payload)
        return response

    async def send_transaction_event_request(self, event: TransactionEvent):
        response = await self.call(event)
        return response

    def queue_transaction_message(self, request):
        """Queues a transaction-related request that the station is to deliver later, such as a
        TransactionEventRequest that it queued while it was offline; the test sends it with call() or
        send_transaction_event_request(). Until then, the station answers a GetTransactionStatusRequest about the
        request's transaction, or without a transactionId, with messagesInQueue true (on_get_transaction_status).
        Returns the request."""
        self._queued_transaction_messages.append(request)
        return request

    def transaction_ongoing(self, transaction_id):
        """Whether the station's transaction with this transactionId has started and not stopped: the station has sent
        or queued a TransactionEventRequest of it, and no Ended one. What it sent is what its connections noted in
        this test, also over an earlier connection (utils.station_transactions)."""
        open_ids, ended_ids = station_transactions(self.id)
        queued = [request for request in self._queued_transaction_messages
                  if _transaction_id(request) == transaction_id]
        started = transaction_id in open_ids or bool(queued)
        ended = transaction_id in ended_ids or any(getattr(request, 'event_type', None) == 'Ended'
                                                   for request in queued)
        return started and not ended

    async def send_clear_cache_request(self, req: ClearCache) -> StatusInfoType:
        response = await self.call(req)
        return response

    async def send_sign_certificate_request(self, csr, certificate_type=None):
        payload = call.SignCertificate(csr=csr, certificate_type=certificate_type)
        response = await self.call(payload)
        return response

    async def send_security_event_notification(self, event_type, timestamp):
        payload = call.SecurityEventNotification(type=event_type, timestamp=timestamp)
        response = await self.call(payload)
        return response

    async def send_boot_notification_with_reason(self, reason, drain=True):
        return await self.send_boot_notification(drain=drain, reason=reason)

    async def send_notify_report(self, request_id, seq_no, report_data, tbc=False):
        payload = call.NotifyReport(
            request_id=request_id,
            generated_at=now_iso(),
            seq_no=seq_no,
            report_data=report_data,
            tbc=tbc,
        )
        response = await self.call(payload)
        return response

    async def wait_for_request(self, received, manual_action=None, timeout=None, until=None):
        """Performs a Manual Action and waits for the CSMS's request: starts the trigger API call `manual_action` (a
        coroutine, or None for a request the CSMS sends by itself), waits until `received`, the event that the
        station's handler of the request sets once it has answered (a _received_... event), is set, and then until
        the trigger API call has returned (utils.finish_manual_action). A trigger API call that fails before the
        request has arrived fails the test at once. timeout: default CSMS_ACTION_TIMEOUT.
        until: a function that tells whether the request that has arrived is the one to wait for; by default any
        request that sets `received` is. The station answers the others as well, and goes on waiting, within the
        same timeout."""
        timeout = int(os.environ.get('CSMS_ACTION_TIMEOUT', '30')) if timeout is None else timeout
        received.clear()
        task = asyncio.ensure_future(manual_action) if manual_action is not None else None
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            waiter = asyncio.ensure_future(received.wait())
            pending = {waiter} | ({task} if task is not None and not task.done() else set())
            while not waiter.done():
                if task is not None and task.done() and task.exception() is not None:
                    waiter.cancel()
                    raise AssertionError(f"The trigger API call failed: {task.exception()!r}") from task.exception()
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                done, pending = await asyncio.wait(pending, timeout=remaining, return_when=asyncio.FIRST_COMPLETED)
                if not pending:
                    break
            if not waiter.done():
                waiter.cancel()
                raise AssertionError(f"The CSMS did not send the request within {timeout} s")
            if until is None or until():
                break
            received.clear()
        if task is not None:
            await finish_manual_action(task)

    def signal_after_answer(self, event):
        """Sets `event` once the answer to the request being handled has been sent: the @after handler of the
        request calls release_signals(). A test that waits for the event then goes on after the station has
        answered, and cannot stop the station before the answer is on its way."""
        self._pending_signals.append(event)

    def release_signals(self):
        """Sets the events that the handler of the request signalled (signal_after_answer)."""
        while self._pending_signals:
            self._pending_signals.pop(0).set()

    @on(Action.set_variables)
    async def on_set_variables(self, set_variable_data, **kwargs):
        logging.info(f"Received SetVariablesRequest: {set_variable_data}")
        self._set_variables_data = set_variable_data
        self.signal_after_answer(self._received_set_variables)

        results = []
        for item in set_variable_data:
            component = item.get('component', item) if isinstance(item, dict) else item
            variable = item.get('variable', item) if isinstance(item, dict) else item
            results.append({
                # The attributeType of the request, Actual when it has none (B05.FR.03, B05.FR.12)
                'attribute_type': (item.get('attribute_type') if isinstance(item, dict) else None) or 'Actual',
                'attribute_status': self._set_variables_response_status,
                'component': component,
                'variable': variable,
            })

        return call_result.SetVariables(set_variable_result=results)

    @after(Action.set_variables)
    def after_set_variables(self, **kwargs):
        self.release_signals()

    @on(Action.trigger_message)
    async def on_trigger_message(self, requested_message, evse=None, **kwargs):
        logging.info(f"Received TriggerMessageRequest: {requested_message}, evse={evse}")
        self._trigger_message_data = requested_message
        self._trigger_message_evse = evse
        self.signal_after_answer(self._received_trigger_message)
        return call_result.TriggerMessage(
            status=self._trigger_message_response_status
        )

    @after(Action.trigger_message)
    def after_trigger_message(self, **kwargs):
        self.release_signals()

    @on(Action.certificate_signed)
    async def on_certificate_signed(self, certificate_chain, certificate_type=None, **kwargs):
        logging.info(f"Received CertificateSignedRequest: chain length={len(certificate_chain)}")
        self._certificate_signed_data = {
            'certificate_chain': certificate_chain,
            'certificate_type': certificate_type,
        }
        self.signal_after_answer(self._received_certificate_signed)
        return call_result.CertificateSigned(
            status=self._certificate_signed_response_status
        )

    @after(Action.certificate_signed)
    def after_certificate_signed(self, **kwargs):
        self.release_signals()

    @on(Action.get_variables)
    async def on_get_variables(self, get_variable_data, **kwargs):
        """Answers each variable with its value: the one the test gave in _get_variables_values, else the one of the
        general pre-conditions (GENERAL_PRECONDITION_VARIABLES), both by "<component.name>.<variable.name>". A
        variable that the station does not know is answered UnknownVariable, without attributeValue (B06.FR.07)."""
        logging.info(f"Received GetVariablesRequest: {get_variable_data}")
        self._get_variables_data = get_variable_data
        self.signal_after_answer(self._received_get_variables)

        results = []
        for item in get_variable_data:
            component = item.get('component', {}) if isinstance(item, dict) else {}
            variable = item.get('variable', {}) if isinstance(item, dict) else {}
            key = f"{component.get('name', '')}.{variable.get('name', '')}"
            value = self._get_variables_values.get(key, GENERAL_PRECONDITION_VARIABLES.get(key))
            result = {
                # The attributeType of the request, Actual when it has none (B06.FR.03, B06.FR.11)
                'attribute_type': (item.get('attribute_type') if isinstance(item, dict) else None) or 'Actual',
                'attribute_status': GetVariableStatusEnumType.accepted,
                'component': component,
                'variable': variable,
            }
            if value is None:
                result['attribute_status'] = GetVariableStatusEnumType.unknown_variable
            else:
                result['attribute_value'] = value
            results.append(result)

        return call_result.GetVariables(get_variable_result=results)

    @after(Action.get_variables)
    def after_get_variables(self, **kwargs):
        self.release_signals()

    @on(Action.get_base_report)
    async def on_get_base_report(self, request_id, report_base, **kwargs):
        logging.info(f"Received GetBaseReportRequest: request_id={request_id}, report_base={report_base}")
        self._get_base_report_data = {'request_id': request_id, 'report_base': report_base}
        self.signal_after_answer(self._received_get_base_report)
        return call_result.GetBaseReport(
            status=GenericDeviceModelStatusEnumType.accepted
        )

    @after(Action.get_base_report)
    def after_get_base_report(self, **kwargs):
        self.release_signals()

    @on(Action.get_report)
    async def on_get_report(self, request_id, **kwargs):
        logging.info(f"Received GetReportRequest: request_id={request_id}, kwargs={kwargs}")
        self._get_report_data = {'request_id': request_id, **kwargs}
        self.signal_after_answer(self._received_get_report)
        return call_result.GetReport(
            status=self._get_report_response_status
        )

    @after(Action.get_report)
    def after_get_report(self, **kwargs):
        self.release_signals()

    @on(Action.reset)
    async def on_reset(self, type, evse_id=None, **kwargs):
        logging.info(f"Received ResetRequest: type={type}, evse_id={evse_id}")
        self._reset_data = {'type': type, 'evse_id': evse_id}
        self.signal_after_answer(self._received_reset)
        # A reset of the whole station (no evseId) that it accepts or schedules is a reboot: the station's next
        # BootNotificationRequest gives it as its reason (B01.FR.09, send_boot_notification)
        if evse_id is None:
            reboot_reason = {ResetStatusEnumType.accepted: 'RemoteReset',
                             ResetStatusEnumType.scheduled: 'ScheduledReset'}.get(self._reset_response_status)
            if reboot_reason is not None:
                _reboot_reasons[self.id] = reboot_reason
        return call_result.Reset(
            status=self._reset_response_status
        )

    @after(Action.reset)
    def after_reset(self, **kwargs):
        self.release_signals()

    @on(Action.clear_cache)
    async def on_clear_cache(self, **kwargs):
        logging.info(f"Received ClearCacheRequest, responding with {self._clear_cache_response_status}")
        self.signal_after_answer(self._received_clear_cache)
        return call_result.ClearCache(
            status=self._clear_cache_response_status
        )

    @after(Action.clear_cache)
    def after_clear_cache(self, **kwargs):
        self.release_signals()

    @on(Action.send_local_list)
    async def on_send_local_list(self, version_number, update_type, local_authorization_list=None, **kwargs):
        logging.info(f"Received SendLocalListRequest: version={version_number}, type={update_type}, "
                     f"entries={len(local_authorization_list) if local_authorization_list else 0}")
        self._send_local_list_data = {
            'version_number': version_number,
            'update_type': update_type,
            'local_authorization_list': local_authorization_list or [],
        }
        self.signal_after_answer(self._received_send_local_list)
        return call_result.SendLocalList(
            status=self._send_local_list_response_status
        )

    @after(Action.send_local_list)
    def after_send_local_list(self, **kwargs):
        self.release_signals()

    @on(Action.get_local_list_version)
    async def on_get_local_list_version(self, **kwargs):
        logging.info(f"Received GetLocalListVersionRequest, responding with version {self._local_list_version}")
        self.signal_after_answer(self._received_get_local_list_version)
        return call_result.GetLocalListVersion(
            version_number=self._local_list_version
        )

    @after(Action.get_local_list_version)
    def after_get_local_list_version(self, **kwargs):
        self.release_signals()

    @on(Action.request_stop_transaction)
    async def on_request_stop_transaction(self, transaction_id, **kwargs):
        logging.info(f"Received RequestStopTransactionRequest: transaction_id={transaction_id}")
        self._request_stop_transaction_data = {'transaction_id': transaction_id}
        self.signal_after_answer(self._received_request_stop_transaction)
        return call_result.RequestStopTransaction(
            status=self._request_stop_transaction_response_status
        )

    @after(Action.request_stop_transaction)
    def after_request_stop_transaction(self, **kwargs):
        self.release_signals()

    @on(Action.get_transaction_status)
    async def on_get_transaction_status(self, transaction_id=None, **kwargs):
        """Answers from the station's transactions and the transaction-related requests it has queued
        (queue_transaction_message), E14. With a transactionId: ongoingIndicator true for a transaction that has not
        stopped (E14.FR.02), false for one that has stopped or that the station does not know (E14.FR.03,
        E14.FR.01); messagesInQueue whether a queued request is about that transaction (E14.FR.04, E14.FR.05).
        Without a transactionId: no ongoingIndicator (E14.FR.06), and messagesInQueue whether the station has queued
        requests at all (E14.FR.07, E14.FR.08)."""
        logging.info(f"Received GetTransactionStatusRequest: transaction_id={transaction_id}")
        self._get_transaction_status_data = {'transaction_id': transaction_id}
        self.signal_after_answer(self._received_get_transaction_status)
        if transaction_id is None:
            return call_result.GetTransactionStatus(messages_in_queue=bool(self._queued_transaction_messages))
        return call_result.GetTransactionStatus(
            messages_in_queue=any(_transaction_id(request) == transaction_id
                                  for request in self._queued_transaction_messages),
            ongoing_indicator=self.transaction_ongoing(transaction_id),
        )

    @after(Action.get_transaction_status)
    def after_get_transaction_status(self, **kwargs):
        self.release_signals()

    @on(Action.request_start_transaction)
    async def on_request_start_transaction(self, id_token, remote_start_id, evse_id=None,
                                           group_id_token=None, charging_profile=None, **kwargs):
        logging.info(f"Received RequestStartTransactionRequest: id_token={id_token}, "
                     f"remote_start_id={remote_start_id}, evse_id={evse_id}")
        self._request_start_transaction_data = {
            'id_token': id_token,
            'remote_start_id': remote_start_id,
            'evse_id': evse_id,
            'group_id_token': group_id_token,
            'charging_profile': charging_profile,
        }
        self.signal_after_answer(self._received_request_start_transaction)
        return call_result.RequestStartTransaction(
            status=self._request_start_transaction_response_status,
            transaction_id=self._request_start_transaction_response_transaction_id,
        )

    @after(Action.request_start_transaction)
    def after_request_start_transaction(self, **kwargs):
        self.release_signals()

    @on(Action.unlock_connector)
    async def on_unlock_connector(self, evse_id, connector_id, **kwargs):
        logging.info(f"Received UnlockConnectorRequest: evse_id={evse_id}, connector_id={connector_id}")
        self._unlock_connector_data = {
            'evse_id': evse_id,
            'connector_id': connector_id,
        }
        self.signal_after_answer(self._received_unlock_connector)
        return call_result.UnlockConnector(
            status=self._unlock_connector_response_status,
        )

    @after(Action.unlock_connector)
    def after_unlock_connector(self, **kwargs):
        self.release_signals()

    @on(Action.change_availability)
    async def on_change_availability(self, operational_status, evse=None, **kwargs):
        logging.info(f"Received ChangeAvailabilityRequest: operational_status={operational_status}, evse={evse}")
        self._change_availability_data = {
            'operational_status': operational_status,
            'evse': evse,
        }
        self.signal_after_answer(self._received_change_availability)
        return call_result.ChangeAvailability(
            status=self._change_availability_response_status
        )

    @after(Action.change_availability)
    def after_change_availability(self, **kwargs):
        self.release_signals()

    @on(Action.reserve_now)
    async def on_reserve_now(self, id, expiry_date_time, id_token, connector_type=None,
                             evse_id=None, group_id_token=None, **kwargs):
        logging.info(f"Received ReserveNowRequest: id={id}, evse_id={evse_id}, id_token={id_token}")
        self._reserve_now_data = {
            'id': id,
            'expiry_date_time': expiry_date_time,
            'id_token': id_token,
            'connector_type': connector_type,
            'evse_id': evse_id,
            'group_id_token': group_id_token,
        }
        self.signal_after_answer(self._received_reserve_now)
        return call_result.ReserveNow(
            status=self._reserve_now_response_status
        )

    @after(Action.reserve_now)
    def after_reserve_now(self, **kwargs):
        self.release_signals()

    @on(Action.cancel_reservation)
    async def on_cancel_reservation(self, reservation_id, **kwargs):
        logging.info(f"Received CancelReservationRequest: reservation_id={reservation_id}")
        self._cancel_reservation_data = {
            'reservation_id': reservation_id,
        }
        self.signal_after_answer(self._received_cancel_reservation)
        return call_result.CancelReservation(
            status=self._cancel_reservation_response_status
        )

    @after(Action.cancel_reservation)
    def after_cancel_reservation(self, **kwargs):
        self.release_signals()

    @on(Action.cost_updated)
    async def on_cost_updated(self, total_cost, transaction_id, **kwargs):
        logging.info(f"Received CostUpdatedRequest: total_cost={total_cost}, transaction_id={transaction_id}")
        self._cost_updated_data = {
            'total_cost': total_cost,
            'transaction_id': transaction_id,
        }
        self.signal_after_answer(self._received_cost_updated)
        return call_result.CostUpdated()

    @after(Action.cost_updated)
    def after_cost_updated(self, **kwargs):
        self.release_signals()

    async def send_reservation_status_update(self, reservation_id, reservation_update_status):
        payload = call.ReservationStatusUpdate(
            reservation_id=reservation_id,
            reservation_update_status=reservation_update_status,
        )
        return await self.call(payload)

    async def send_meter_values(
        self,
        evse_id,
        sampled_values=None,
        skip_schema_validation=False,
        timestamp=None,
    ):
        if sampled_values is None:
            sampled_values = [{'value': 0.0, 'context': 'Trigger'}]
        payload = call.MeterValues(
            evse_id=evse_id,
            meter_value=[{
                'timestamp': timestamp or now_iso(),
                'sampled_value': sampled_values,
            }],
        )
        return await self.call(payload, skip_schema_validation=skip_schema_validation)

    async def send_log_status_notification_request(self, status='Idle'):
        payload = call.LogStatusNotification(status=status)
        return await self.call(payload)

    async def send_firmware_status_notification_request(self, status='Idle', request_id=None):
        """Sends a FirmwareStatusNotificationRequest. Unless status is Idle, it carries the requestId of the firmware
        update (L01.FR.20): by default that of the UpdateFirmwareRequest that the station accepted last
        (firmware_update_request_id)."""
        if request_id is None and str(getattr(status, 'value', status)) != 'Idle':
            request_id = self.firmware_update_request_id
        payload = call.FirmwareStatusNotification(status=status, request_id=request_id)
        return await self.call(payload)

    async def send_data_transfer(self, vendor_id, message_id=None, data=None):
        payload = call.DataTransfer(vendor_id=vendor_id, message_id=message_id, data=data)
        return await self.call(payload)

    async def send_heartbeat_request(self):
        payload = call.Heartbeat()
        return await self.call(payload)

    @on(Action.update_firmware)
    async def on_update_firmware(self, request_id, firmware, retries=None, retry_interval=None, **kwargs):
        logging.info(f"Received UpdateFirmwareRequest: request_id={request_id}")
        self._update_firmware_data = {
            'request_id': request_id,
            'firmware': firmware,
            'retries': retries,
            'retry_interval': retry_interval,
        }
        self.signal_after_answer(self._received_update_firmware)
        return call_result.UpdateFirmware(
            status=self._update_firmware_response_status
        )

    @after(Action.update_firmware)
    def after_update_firmware(self, **kwargs):
        self.release_signals()

    @on(Action.publish_firmware)
    async def on_publish_firmware(self, location, checksum, request_id, retries=None,
                                  retry_interval=None, **kwargs):
        logging.info(f"Received PublishFirmwareRequest: request_id={request_id}, location={location}")
        self._publish_firmware_data = {
            'location': location,
            'checksum': checksum,
            'request_id': request_id,
            'retries': retries,
            'retry_interval': retry_interval,
        }
        self.signal_after_answer(self._received_publish_firmware)
        return call_result.PublishFirmware(
            status=self._publish_firmware_response_status
        )

    @after(Action.publish_firmware)
    def after_publish_firmware(self, **kwargs):
        self.release_signals()

    @on(Action.unpublish_firmware)
    async def on_unpublish_firmware(self, checksum, **kwargs):
        logging.info(f"Received UnpublishFirmwareRequest: checksum={checksum}")
        self._unpublish_firmware_data = {
            'checksum': checksum,
        }
        self.signal_after_answer(self._received_unpublish_firmware)
        return call_result.UnpublishFirmware(
            status=self._unpublish_firmware_response_status
        )

    @after(Action.unpublish_firmware)
    def after_unpublish_firmware(self, **kwargs):
        self.release_signals()

    async def send_publish_firmware_status_notification_request(self, status, location=None, request_id=None):
        kwargs = {'status': status}
        if location is not None:
            kwargs['location'] = location
        if request_id is not None:
            kwargs['request_id'] = request_id
        payload = call.PublishFirmwareStatusNotification(**kwargs)
        return await self.call(payload)

    @on(Action.install_certificate)
    async def on_install_certificate(self, certificate_type, certificate, **kwargs):
        logging.info(f"Received InstallCertificateRequest: certificate_type={certificate_type}")
        self._install_certificate_data = {
            'certificate_type': certificate_type,
            'certificate': certificate,
        }
        self.signal_after_answer(self._received_install_certificate)
        return call_result.InstallCertificate(
            status=self._install_certificate_response_status
        )

    @after(Action.install_certificate)
    def after_install_certificate(self, **kwargs):
        self.release_signals()

    @on(Action.get_installed_certificate_ids)
    async def on_get_installed_certificate_ids(self, certificate_type=None, **kwargs):
        logging.info(f"Received GetInstalledCertificateIdsRequest: certificate_type={certificate_type}")
        self._get_installed_certificate_ids_data = {
            'certificate_type': certificate_type,
        }
        self.signal_after_answer(self._received_get_installed_certificate_ids)
        return call_result.GetInstalledCertificateIds(
            status=self._get_installed_certificate_ids_response_status,
            certificate_hash_data_chain=self._get_installed_certificate_ids_response_chain,
        )

    @after(Action.get_installed_certificate_ids)
    def after_get_installed_certificate_ids(self, **kwargs):
        self.release_signals()

    @on(Action.delete_certificate)
    async def on_delete_certificate(self, certificate_hash_data, **kwargs):
        logging.info(f"Received DeleteCertificateRequest: hash_data={certificate_hash_data}")
        self._delete_certificate_data = {
            'certificate_hash_data': certificate_hash_data,
        }
        self.signal_after_answer(self._received_delete_certificate)
        return call_result.DeleteCertificate(
            status=self._delete_certificate_response_status
        )

    @after(Action.delete_certificate)
    def after_delete_certificate(self, **kwargs):
        self.release_signals()

    @on(Action.set_network_profile)
    async def on_set_network_profile(self, configuration_slot, connection_data, **kwargs):
        logging.info(f"Received SetNetworkProfileRequest: slot={configuration_slot}, "
                     f"connection_data={connection_data}")
        self._set_network_profile_data = {
            'configuration_slot': configuration_slot,
            'connection_data': connection_data,
        }
        self.signal_after_answer(self._received_set_network_profile)
        return call_result.SetNetworkProfile(
            status=self._set_network_profile_response_status
        )

    @after(Action.set_network_profile)
    def after_set_network_profile(self, **kwargs):
        self.release_signals()

    async def send_get_certificate_status_request(self, ocsp_request_data):
        payload = call.GetCertificateStatus(ocsp_request_data=ocsp_request_data)
        return await self.call(payload)

    async def send_get_15118_ev_certificate_request(self, iso15118_schema_version, action, exi_request):
        payload = call.Get15118EVCertificate(
            iso15118_schema_version=iso15118_schema_version,
            action=action,
            exi_request=exi_request,
        )
        return await self.call(payload)

    @on(Action.get_monitoring_report)
    async def on_get_monitoring_report(self, request_id, component_variable=None,
                                        monitoring_criteria=None, **kwargs):
        logging.info(f"Received GetMonitoringReportRequest: request_id={request_id}, "
                     f"monitoring_criteria={monitoring_criteria}, component_variable={component_variable}")
        self._get_monitoring_report_data = {
            'request_id': request_id,
            'component_variable': component_variable,
            'monitoring_criteria': monitoring_criteria,
        }
        self.signal_after_answer(self._received_get_monitoring_report)
        return call_result.GetMonitoringReport(
            status=self._get_monitoring_report_response_status
        )

    @after(Action.get_monitoring_report)
    def after_get_monitoring_report(self, **kwargs):
        self.release_signals()

    @on(Action.set_monitoring_base)
    async def on_set_monitoring_base(self, monitoring_base, **kwargs):
        logging.info(f"Received SetMonitoringBaseRequest: monitoring_base={monitoring_base}")
        self._set_monitoring_base_data = {
            'monitoring_base': monitoring_base,
        }
        self.signal_after_answer(self._received_set_monitoring_base)
        return call_result.SetMonitoringBase(
            status=self._set_monitoring_base_response_status
        )

    @after(Action.set_monitoring_base)
    def after_set_monitoring_base(self, **kwargs):
        self.release_signals()

    @on(Action.set_variable_monitoring)
    async def on_set_variable_monitoring(self, set_monitoring_data, **kwargs):
        logging.info(f"Received SetVariableMonitoringRequest: {set_monitoring_data}")
        self._set_variable_monitoring_data = set_monitoring_data
        self.signal_after_answer(self._received_set_variable_monitoring)

        if self._set_variable_monitoring_response_results is not None:
            return call_result.SetVariableMonitoring(
                set_monitoring_result=self._set_variable_monitoring_response_results
            )

        # Every monitor is accepted, with its id: the one of the request, or one that the station generates for a
        # new monitor (N04.FR.11)
        results = []
        for item in set_monitoring_data:
            if isinstance(item, dict):
                results.append({
                    'id': item['id'] if item.get('id') is not None else next(self._monitor_ids),
                    'status': SetMonitoringStatusEnumType.accepted,
                    'type': item.get('type', 'Delta'),
                    'severity': item.get('severity', 0),
                    'component': item.get('component', {}),
                    'variable': item.get('variable', {}),
                })
            else:
                results.append({
                    'id': next(self._monitor_ids),
                    'status': SetMonitoringStatusEnumType.accepted,
                    'type': 'Delta',
                    'severity': 0,
                    'component': {},
                    'variable': {},
                })
        return call_result.SetVariableMonitoring(set_monitoring_result=results)

    @after(Action.set_variable_monitoring)
    def after_set_variable_monitoring(self, **kwargs):
        self.release_signals()

    @on(Action.set_monitoring_level)
    async def on_set_monitoring_level(self, severity, **kwargs):
        logging.info(f"Received SetMonitoringLevelRequest: severity={severity}")
        self._set_monitoring_level_data = {
            'severity': severity,
        }
        self.signal_after_answer(self._received_set_monitoring_level)
        return call_result.SetMonitoringLevel(
            status=self._set_monitoring_level_response_status
        )

    @after(Action.set_monitoring_level)
    def after_set_monitoring_level(self, **kwargs):
        self.release_signals()

    @on(Action.clear_variable_monitoring)
    async def on_clear_variable_monitoring(self, id, **kwargs):
        logging.info(f"Received ClearVariableMonitoringRequest: id={id}")
        self._clear_variable_monitoring_data = {
            'id': id,
        }
        self._clear_variable_monitoring_requests.append(list(id))
        self.signal_after_answer(self._received_clear_variable_monitoring)

        # One ClearMonitoringResult (status and id) per monitor id in the request
        results = [{'status': self._clear_variable_monitoring_response_status, 'id': monitor_id}
                   for monitor_id in id]
        return call_result.ClearVariableMonitoring(clear_monitoring_result=results)

    @after(Action.clear_variable_monitoring)
    def after_clear_variable_monitoring(self, **kwargs):
        self.release_signals()

    @on(Action.customer_information)
    async def on_customer_information(self, request_id, report, clear,
                                       customer_certificate=None, id_token=None,
                                       customer_identifier=None, **kwargs):
        logging.info(f"Received CustomerInformationRequest: request_id={request_id}, "
                     f"report={report}, clear={clear}")
        self._customer_information_data = {
            'request_id': request_id,
            'report': report,
            'clear': clear,
            'customer_certificate': customer_certificate,
            'id_token': id_token,
            'customer_identifier': customer_identifier,
        }
        self.signal_after_answer(self._received_customer_information)
        return call_result.CustomerInformation(
            status=self._customer_information_response_status
        )

    @after(Action.customer_information)
    def after_customer_information(self, **kwargs):
        self.release_signals()

    @on(Action.get_log)
    async def on_get_log(self, log, log_type, request_id, retries=None,
                          retry_interval=None, **kwargs):
        logging.info(f"Received GetLogRequest: request_id={request_id}, log_type={log_type}")
        self._get_log_data = {
            'log': log,
            'log_type': log_type,
            'request_id': request_id,
            'retries': retries,
            'retry_interval': retry_interval,
        }
        self.signal_after_answer(self._received_get_log)
        # With the log available (Accepted, or AcceptedCanceled for a new upload that cancels the one in progress), the
        # station names the file it uploads, which it appends to a remoteLocation that ends with "/" (N01.FR.21)
        filename = None
        if str(getattr(self._get_log_response_status, 'value', self._get_log_response_status)) in (
                'Accepted', 'AcceptedCanceled'):
            filename = f"{getattr(log_type, 'value', log_type)}-{request_id}.log"
        return call_result.GetLog(
            status=self._get_log_response_status,
            filename=filename,
        )

    @after(Action.get_log)
    def after_get_log(self, **kwargs):
        self.release_signals()

    async def send_notify_monitoring_report(self, request_id, seq_no, monitor=None, tbc=False):
        payload = call.NotifyMonitoringReport(
            request_id=request_id,
            seq_no=seq_no,
            generated_at=now_iso(),
            monitor=monitor,
            tbc=tbc,
        )
        return await self.call(payload)

    async def send_notify_customer_information(self, data, seq_no, request_id, tbc=False):
        payload = call.NotifyCustomerInformation(
            data=data,
            seq_no=seq_no,
            generated_at=now_iso(),
            request_id=request_id,
            tbc=tbc,
        )
        return await self.call(payload)

    @on(Action.set_display_message)
    async def on_set_display_message(self, message, **kwargs):
        logging.info(f"Received SetDisplayMessageRequest: {message}")
        self._set_display_message_data = {
            'message': message,
        }
        self.signal_after_answer(self._received_set_display_message)
        return call_result.SetDisplayMessage(
            status=self._set_display_message_response_status
        )

    @after(Action.set_display_message)
    def after_set_display_message(self, **kwargs):
        self.release_signals()

    @on(Action.get_display_messages)
    async def on_get_display_messages(self, request_id, id=None, priority=None, state=None, **kwargs):
        logging.info(f"Received GetDisplayMessagesRequest: request_id={request_id}, id={id}, "
                     f"priority={priority}, state={state}")
        self._get_display_messages_data = {
            'request_id': request_id,
            'id': id,
            'priority': priority,
            'state': state,
        }
        self.signal_after_answer(self._received_get_display_messages)
        return call_result.GetDisplayMessages(
            status=self._get_display_messages_response_status
        )

    @after(Action.get_display_messages)
    def after_get_display_messages(self, **kwargs):
        self.release_signals()

    @on(Action.clear_display_message)
    async def on_clear_display_message(self, id, **kwargs):
        logging.info(f"Received ClearDisplayMessageRequest: id={id}")
        self._clear_display_message_data = {
            'id': id,
        }
        self.signal_after_answer(self._received_clear_display_message)
        return call_result.ClearDisplayMessage(
            status=self._clear_display_message_response_status
        )

    @after(Action.clear_display_message)
    def after_clear_display_message(self, **kwargs):
        self.release_signals()

    @on(Action.set_charging_profile)
    async def on_set_charging_profile(self, evse_id, charging_profile, **kwargs):
        """Answers a SetChargingProfileRequest with _set_charging_profile_response_status, and keeps it in
        _set_charging_profile_data and _set_charging_profile_requests (reusable state ISO15118SmartCharging, the smart
        charging tests). A profile with chargingProfilePurpose ChargingStationExternalConstraints, which a CSMS may not
        send, is answered Rejected, with statusInfo.reasonCode UnsupportedPurpose (K01.FR.62, errata 2026-09 2.15)."""
        logging.info(f"Received SetChargingProfileRequest: evse_id={evse_id}, charging_profile={charging_profile}")
        self._set_charging_profile_data = {'evse_id': evse_id, 'charging_profile': charging_profile}
        self._set_charging_profile_requests.append(self._set_charging_profile_data)
        self.signal_after_answer(self._received_set_charging_profile)
        purpose = charging_profile.get('charging_profile_purpose') if isinstance(charging_profile, dict) else None
        if purpose == 'ChargingStationExternalConstraints':
            return call_result.SetChargingProfile(status=ChargingProfileStatusEnumType.rejected,
                                                  status_info={'reason_code': 'UnsupportedPurpose'})
        return call_result.SetChargingProfile(status=self._set_charging_profile_response_status)

    # The handlers of these requests are in the test files, in subclasses: their signals too are
    # set once the answer has been sent.
    @after(Action.set_charging_profile)
    def after_set_charging_profile(self, **kwargs):
        self.release_signals()

    @after(Action.clear_charging_profile)
    def after_clear_charging_profile(self, **kwargs):
        self.release_signals()

    @after(Action.get_charging_profiles)
    def after_get_charging_profiles(self, **kwargs):
        self.release_signals()

    @after(Action.get_composite_schedule)
    def after_get_composite_schedule(self, **kwargs):
        self.release_signals()

    async def send_notify_display_messages(self, request_id, message_info=None, tbc=None):
        payload = call.NotifyDisplayMessages(
            request_id=request_id,
            message_info=message_info,
            tbc=tbc,
        )
        return await self.call(payload)
