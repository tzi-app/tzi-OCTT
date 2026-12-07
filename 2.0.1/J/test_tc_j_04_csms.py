"""
Test case name      Clock-aligned Meter Values - Signed
Test case Id        TC_J_04_CSMS
Use case Id(s)      J01
Requirement(s)      J01.FR.21
System under test   CSMS

Requirement Details:
    J01.FR.21: The Charging Station SHALL retrieve signed meter values from components that support data signing and put them in the signedMeterValue field.
        Precondition: AlignedDataSignReadings is true

Description         The Charging Station samples the electrical meter or other sensor/transducer hardware to provide
                    information about its Meter Values. Depending on configuration settings, the Charging Station will
                    send Meter Values.
Purpose             To verify if the CSMS is able to handle a Charging Station sending clock-aligned Meter Values, when
                    a transaction ends.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     State is EnergyTransferStarted

Main (Test scenario)
1. Execute Reusable State EVDisconnected
    - The TransactionEventRequest containing eventType Ended contains the MeterValue field.
    - timestamp <The intervals between the timestamps of the received Meter Value messages equals the configured value
      at configured clock-aligned Tx ended Meter Values interval>.
    - sampledValue.context is Sample.Clock AND the last one has Transaction.End
    - sampledValue.signedMeterValue is <Generated SignedMeterValueType>
    Note(s):
    - This step will be executed after the <Configured transaction duration> is reached.
    - This causes the transaction to stop.

Tool validations
N/a

Post scenario validations:
N/a

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                    - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                - the address of the station's security profile (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                     - the CA certificate that verifies the CSMS's server certificate, at a
                                      wss:// address (default certs/ca.pem)
    CP201_SP1                       - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD          - the station's Basic Auth password (default test1234test1234)
    VALID_ID_TOKEN                  - <Configured valid_idtoken_idtoken>: the idToken of the Authorized and
                                      StopAuthorized states (default AABBCC01)
    VALID_ID_TOKEN_TYPE             - <Configured valid_idtoken_type> (default ISO14443)
    CONFIGURED_EVSE_ID              - <Configured evseId>: the EVSE of the transaction. The signed meter values of its
                                      meter are generated with a key of the meter that is made for the test run
                                      (default 1)
    CONFIGURED_CONNECTOR_ID         - <Configured connectorId>: the connector of the transaction (default 1)
    TRANSACTION_DURATION            - <Configured transaction duration>, in seconds: step 1 is executed after it, as
                                      StopAuthorized waits it (default 5)
    TX_ENDED_METER_VALUES_INTERVAL  - <configured clock-aligned Tx ended Meter Values interval>, in seconds: at most
                                      TRANSACTION_DURATION, for clock-aligned moments to fall in the transaction
                                      (default 1)
"""
import asyncio
import base64
import itertools
import json
import math
import os
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    ChargingStateEnumType,
    ConnectorStatusEnumType,
    ReasonEnumType,
    TransactionEventEnumType,
    TriggerReasonEnumType,
)

from reusable_states.authorized import authorized
from reusable_states.energy_transfer_started import energy_transfer_started
from reusable_states.ev_connected_post_session import ev_connected_post_session
from reusable_states.stop_authorized import stop_authorized
from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import get_basic_auth_headers, iso_timestamp

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
VALID_ID_TOKEN = os.environ['VALID_ID_TOKEN']
VALID_ID_TOKEN_TYPE = os.environ['VALID_ID_TOKEN_TYPE']
TX_ENDED_METER_VALUES_INTERVAL = int(os.environ['TX_ENDED_METER_VALUES_INTERVAL'])

# The energy register (Wh) of the EVSE's meter when the energy transfer starts, and the power (W) at which the EV
# charges
METER_START = 12000.0
CHARGING_POWER = 7400.0

# The meter signs its readings with its own P-256 key (ECDSA with SHA-256), in the OCMF format
METER_KEY = ec.generate_private_key(ec.SECP256R1())
METER_SERIAL_NUMBER = 'TZI-METER-0001'
SIGNING_METHOD = 'ECDSA-secp256r1-SHA256'
ENCODING_METHOD = 'OCMF'
# OCMF reading types (TX): B the begin of the transaction, C a reading during it, E its end
OCMF_READING_TYPES = {'Transaction.Begin': 'B', 'Transaction.End': 'E'}
_ocmf_pages = itertools.count(1)


def signed_meter_value(value, moment, context):
    """A <Generated SignedMeterValueType> for a reading of the energy register: signedMeterData is the reading in the
    OCMF format ("OCMF|<data>|<signature>"), signed by the meter and Base64 encoded; publicKey is the meter's public key
    (DER), Base64 encoded, which the field requires."""
    data = json.dumps({
        'FV': '1.0',
        'GI': 'TZI mock energy meter',
        'GS': METER_SERIAL_NUMBER,
        'PG': f'T{next(_ocmf_pages)}',
        'MS': METER_SERIAL_NUMBER,
        'RD': [{
            'TM': moment.strftime('%Y-%m-%dT%H:%M:%S,') + f'{moment.microsecond // 1000:03d}+0000 S',
            'TX': OCMF_READING_TYPES.get(context, 'C'),
            'RV': value,
            'RI': '1-b:1.8.0',
            'RU': 'Wh',
            'ST': 'G',
        }],
    }, separators=(',', ':'))
    signature = METER_KEY.sign(data.encode('utf-8'), ec.ECDSA(hashes.SHA256()))
    ocmf = f"OCMF|{data}|" + json.dumps({'SA': SIGNING_METHOD, 'SD': signature.hex()}, separators=(',', ':'))
    public_key = METER_KEY.public_key().public_bytes(serialization.Encoding.DER,
                                                     serialization.PublicFormat.SubjectPublicKeyInfo)
    return {
        'signed_meter_data': base64.b64encode(ocmf.encode('utf-8')).decode('ascii'),
        'signing_method': SIGNING_METHOD,
        'encoding_method': ENCODING_METHOD,
        'public_key': base64.b64encode(public_key).decode('ascii'),
    }


def clock_aligned_moments(start, end, interval):
    """The clock-aligned moments from start to end: the whole multiples of `interval` seconds after midnight (UTC). The
    clock-aligned Tx ended interval divides the day into "evenly spaced meter data aggregation intervals per day,
    starting at 00:00:00 (midnight)" (AlignedDataTxEndedInterval)."""
    midnight = start.replace(hour=0, minute=0, second=0, microsecond=0)
    moment = midnight + timedelta(seconds=math.ceil((start - midnight).total_seconds() / interval) * interval)
    moments = []
    while moment <= end:
        moments.append(moment)
        moment += timedelta(seconds=interval)
    return moments


def register_at(moment, charging_since, charging_until):
    """The energy register (Wh) of the EVSE's meter at a moment of the transaction: METER_START when the energy
    transfer starts, then going up at CHARGING_POWER until the authorization stops (StopAuthorized)."""
    charging = (min(moment, charging_until) - charging_since).total_seconds()
    return round(METER_START + CHARGING_POWER * max(0.0, charging) / 3600, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_j_04(connection):
    """Clock-aligned Meter Values - Signed (J01.FR.21).
    J01.FR.21: The Charging Station SHALL retrieve signed meter values from components that support data signing and put them in the signedMeterValue field.
        Precondition: AlignedDataSignReadings is true
    """
    assert connection.open
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Before: State is EnergyTransferStarted (EnergyTransferStarted runs Authorized first)
    transaction_id = await authorized(cp, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    transaction_start = datetime.now(timezone.utc)
    await energy_transfer_started(cp, transaction_id)
    charging_since = datetime.now(timezone.utc)

    # 1. Execute Reusable State EVDisconnected. Its Before: "If State is NOT EVConnectedPostSession then execute
    #    Reusable State EVConnectedPostSession", whose Before: "If State is NOT StopAuthorized then execute Reusable
    #    State StopAuthorized". Note(s): This step will be executed after the <Configured transaction duration> is
    #    reached (StopAuthorized waits it). This causes the transaction to stop.
    await stop_authorized(cp, transaction_id, VALID_ID_TOKEN, VALID_ID_TOKEN_TYPE)
    charging_until = datetime.now(timezone.utc)
    await ev_connected_post_session(cp, transaction_id)

    #    EVDisconnected 1. The Test System notifies the CSMS about the status change of the connector:
    #       StatusNotificationRequest connectorStatus Available, NotifyEventRequest trigger Delta, actualValue
    #       Available, component.name Connector, variable.name AvailabilityState
    #    2. The CSMS responds accordingly.
    await cp.send_connector_status(ConnectorStatusEnumType.available)

    #    3. The Test System sends a TransactionEventRequest With triggerReason is EVCommunicationLost,
    #       transactionInfo.chargingState is Idle, transactionInfo.stoppedReason is EVDisconnected, eventType is Ended.
    #       It contains the MeterValue field: the clock-aligned readings of the transaction, one every <configured
    #       clock-aligned Tx ended Meter Values interval> (sampledValue.context Sample.Clock), and the last one at the
    #       end, with Transaction.End; each sampledValue with a signedMeterValue (J01.FR.21).
    #    4. The CSMS responds with a TransactionEventResponse
    def reading(moment, context):
        value = register_at(moment, charging_since, charging_until)
        return {'timestamp': iso_timestamp(moment), 'sampled_value': [
            {'value': value, 'context': context, 'signed_meter_value': signed_meter_value(value, moment, context)}]}

    end = datetime.now(timezone.utc)
    meter_value = [reading(moment, 'Sample.Clock')
                   for moment in clock_aligned_moments(transaction_start, end, TX_ENDED_METER_VALUES_INTERVAL)]
    meter_value.append(reading(end, 'Transaction.End'))
    await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventEnumType.ended,
        timestamp=iso_timestamp(end),
        trigger_reason=TriggerReasonEnumType.ev_communication_lost,
        seq_no=cp.next_seq_no(),
        transaction_info={
            'transaction_id': transaction_id,
            'charging_state': ChargingStateEnumType.idle,
            'stopped_reason': ReasonEnumType.ev_disconnected,
        },
        evse={'id': CONFIGURED_EVSE_ID, 'connector_id': CONFIGURED_CONNECTOR_ID},
        meter_value=meter_value,
    ))

    await cp.stop_when_quiet(start_task)
