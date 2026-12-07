"""
Test case name      Get Base Report - ConfigurationInventory
Test case Id        TC_B_12_CSMS
Use case Id(s)      B07
Requirement(s)      B07.FR.07
System under test   CSMS

Requirement Details:
    B07.FR.07: Then the Charging Station SHALL respond with a NotifyReportRequest to report on all component-variables that can be set by the operator including their VariableCharacteristics.
        Precondition: B07.FR.01 AND When reportBase is ConfigurationInventory

Description         CSMS requests a ConfigurationInventory base report.
Purpose             To test that CSMS supports the ConfigurationInventory base report.
Prerequisite(s)     N/a

Before (Preparations)
Configuration State:   N/a
Memory State:          N/a
Reusable State(s):     N/a

Main (Test scenario)
1. Manually instruct CSMS to retrieve a ConfigurationInventory report.
2. Test System responds with: GetBaseReportResponse

Tool validations
* Step 1:
    Message: GetBaseReportRequest with:
    - requestId has integer value >= 0
    - reportBase = ConfigurationInventory

Post scenario validations:
CSMS receives all NotifyReportRequest message for this requestId and is able to show the result of configuration
inventory to an operator.

--- Not part of the official test case ---

Configuration (tzi-OCTT settings)
    CSMS_ADDRESS                              - the address of the CSMS (default wss://localhost:9000)
    CSMS_ADDRESS_SP1                          - the address of the CSMS for security profile 1, the station's profile
                                                (default empty: CSMS_ADDRESS)
    TLS_CA_CERT                               - the CA certificate that the station verifies the CSMS's server
                                                certificate with, at a wss:// address (default certs/ca.pem)
    CP201_SP1                                 - the station's identity (default CP201_SP1)
    BASIC_AUTH_CP_PASSWORD                    - the station's Basic Auth password (default test1234test1234)
    CONFIGURED_CONFIGURATION_SLOT             - in the NotifyReportRequest, which reports the ReadWrite variables of the
                                                station's device model (that of TC_B_13):
                                                OCPPCommCtrlr.NetworkConfigurationPriority, and the first slot of its
                                                valuesList (default 1)
    CONFIGURED_NON_ACTIVE_CONFIGURATION_SLOT  - the other slot of that valuesList (default 2)
    CONFIGURED_EV_CONNECTION_TIMEOUT          - TxCtrlr.EVConnectionTimeOut (default 5)
    SAMPLED_METER_VALUES_INTERVAL             - SampledDataCtrlr.TxUpdatedInterval (default 1)
    TX_ENDED_METER_VALUES_INTERVAL            - SampledDataCtrlr.TxEndedInterval (default 1)
    CLOCK_ALIGNED_METER_VALUES_INTERVAL       - AlignedDataCtrlr.Interval and TxEndedInterval (default 1)
    CONFIGURED_CSR_ORGANIZATION               - SecurityCtrlr.OrganizationName (default TZI Test)
"""

import asyncio
import logging
import os

import pytest

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_NUMBER_OF_EVSES, TziChargePoint
from trigger import get_base_report
from utils import get_basic_auth_headers, now_iso

logging.basicConfig(level=logging.INFO)

BASIC_AUTH_CP = os.environ['CP201_SP1']
BASIC_AUTH_CP_PASSWORD = os.environ['BASIC_AUTH_CP_PASSWORD']
CONFIGURED_CONNECTOR_TYPE = os.environ['CONFIGURED_CONNECTOR_TYPE']
CONFIGURED_NUMBER_PHASES = os.environ['CONFIGURED_NUMBER_PHASES']
CONFIGURED_CONFIGURATION_SLOT = os.environ['CONFIGURED_CONFIGURATION_SLOT']
CONFIGURED_NON_ACTIVE_CONFIGURATION_SLOT = os.environ['CONFIGURED_NON_ACTIVE_CONFIGURATION_SLOT']
CONFIGURED_MESSAGE_TIMEOUT = os.environ['CONFIGURED_MESSAGE_TIMEOUT']
CONFIGURED_EV_CONNECTION_TIMEOUT = os.environ['CONFIGURED_EV_CONNECTION_TIMEOUT']
SAMPLED_METER_VALUES_INTERVAL = os.environ['SAMPLED_METER_VALUES_INTERVAL']
TX_ENDED_METER_VALUES_INTERVAL = os.environ['TX_ENDED_METER_VALUES_INTERVAL']
CLOCK_ALIGNED_METER_VALUES_INTERVAL = os.environ['CLOCK_ALIGNED_METER_VALUES_INTERVAL']
CONFIGURED_CSR_ORGANIZATION = os.environ['CONFIGURED_CSR_ORGANIZATION']

MEASURANDS = 'Energy.Active.Import.Register'
AVAILABILITY_STATES = 'Available,Occupied,Reserved,Unavailable,Faulted'
READ_WRITE = 'ReadWrite'


def report_variable(component, variable, value, data_type, mutability='ReadOnly', instance=None, evse=None,
                    unit=None, values_list=None, max_limit=None):
    """The ReportDataType of a variable: its Actual attribute and its VariableCharacteristics (unit: "When the
    transmitted value has a unit, this field SHALL be included"; valuesList: "Mandatory when dataType = OptionList,
    MemberList or SequenceList")."""
    characteristics = {'data_type': data_type, 'supports_monitoring': True}
    for key, characteristic in (('unit', unit), ('values_list', values_list), ('max_limit', max_limit)):
        if characteristic is not None:
            characteristics[key] = characteristic
    report = {
        'component': {'name': component},
        'variable': {'name': variable},
        'variable_attribute': [{'type': 'Actual', 'value': value, 'mutability': mutability}],
        'variable_characteristics': characteristics,
    }
    if evse is not None:
        report['component']['evse'] = evse
    if instance is not None:
        report['variable']['instance'] = instance
    return report


def device_model(security_profile):
    """The station's component-variables: the required variables of the referenced components (Part 2, Referenced
    Components and Variables) of the functional blocks the station implements, the Charging Infrastructure variables
    of the station, each EVSE and its connector, and the variables of the general pre-conditions of the CSMS test
    cases (Part 6)."""
    model = [
        # General
        report_variable('OCPPCommCtrlr', 'ActiveNetworkProfile', CONFIGURED_CONFIGURATION_SLOT, 'integer'),
        report_variable('OCPPCommCtrlr', 'MessageTimeout', CONFIGURED_MESSAGE_TIMEOUT, 'integer', instance='Default',
                        unit='s'),
        report_variable('OCPPCommCtrlr', 'FileTransferProtocols', 'HTTPS', 'MemberList', values_list='HTTP,HTTPS'),
        report_variable('OCPPCommCtrlr', 'NetworkConfigurationPriority', CONFIGURED_CONFIGURATION_SLOT,
                        'SequenceList', READ_WRITE,
                        values_list=f'{CONFIGURED_CONFIGURATION_SLOT},{CONFIGURED_NON_ACTIVE_CONFIGURATION_SLOT}'),
        report_variable('OCPPCommCtrlr', 'NetworkProfileConnectionAttempts', '3', 'integer', READ_WRITE),
        report_variable('OCPPCommCtrlr', 'OfflineThreshold', '60', 'integer', READ_WRITE, unit='s'),
        report_variable('OCPPCommCtrlr', 'MessageAttempts', '3', 'integer', READ_WRITE, instance='TransactionEvent'),
        report_variable('OCPPCommCtrlr', 'MessageAttemptInterval', '60', 'integer', READ_WRITE,
                        instance='TransactionEvent', unit='s'),
        report_variable('OCPPCommCtrlr', 'UnlockOnEVSideDisconnect', 'true', 'boolean', READ_WRITE),
        report_variable('OCPPCommCtrlr', 'ResetRetries', '2', 'integer', READ_WRITE),
        report_variable('DeviceDataCtrlr', 'ItemsPerMessage', '10', 'integer', instance='GetReport'),
        report_variable('DeviceDataCtrlr', 'ItemsPerMessage', '10', 'integer', instance='GetVariables'),
        report_variable('DeviceDataCtrlr', 'ItemsPerMessage', '10', 'integer', instance='SetVariables'),
        report_variable('DeviceDataCtrlr', 'BytesPerMessage', '4096', 'integer', instance='GetReport'),
        report_variable('DeviceDataCtrlr', 'BytesPerMessage', '4096', 'integer', instance='GetVariables'),
        report_variable('DeviceDataCtrlr', 'BytesPerMessage', '4096', 'integer', instance='SetVariables'),
        report_variable('ClockCtrlr', 'DateTime', now_iso(), 'dateTime'),
        report_variable('ClockCtrlr', 'TimeSource', 'Heartbeat', 'SequenceList', READ_WRITE, values_list='Heartbeat'),
        # Security
        report_variable('SecurityCtrlr', 'OrganizationName', CONFIGURED_CSR_ORGANIZATION, 'string', READ_WRITE),
        report_variable('SecurityCtrlr', 'CertificateEntries', '0', 'integer', max_limit=10),
        report_variable('SecurityCtrlr', 'SecurityProfile', str(security_profile), 'integer'),
        report_variable('SecurityCtrlr', 'AdditionalRootCertificateCheck', 'false', 'boolean'),
        # Authorization
        report_variable('AuthCtrlr', 'Enabled', 'true', 'boolean', READ_WRITE),
        report_variable('AuthCtrlr', 'AuthorizeRemoteStart', 'false', 'boolean', READ_WRITE),
        report_variable('AuthCtrlr', 'LocalAuthorizeOffline', 'true', 'boolean', READ_WRITE),
        report_variable('AuthCtrlr', 'LocalPreAuthorize', 'false', 'boolean', READ_WRITE),
        # Transaction
        report_variable('TxCtrlr', 'EVConnectionTimeOut', CONFIGURED_EV_CONNECTION_TIMEOUT, 'integer', READ_WRITE,
                        unit='s'),
        report_variable('TxCtrlr', 'StopTxOnEVSideDisconnect', 'true', 'boolean', READ_WRITE),
        report_variable('TxCtrlr', 'TxStartPoint', 'EVConnected,Authorized', 'MemberList', READ_WRITE,
                        values_list='EVConnected,Authorized'),
        report_variable('TxCtrlr', 'TxStopPoint', 'EVConnected', 'MemberList', READ_WRITE,
                        values_list='EVConnected,Authorized'),
        report_variable('TxCtrlr', 'StopTxOnInvalidId', 'true', 'boolean', READ_WRITE),
        # Metering
        report_variable('SampledDataCtrlr', 'TxStartedMeasurands', MEASURANDS, 'MemberList', READ_WRITE,
                        values_list=MEASURANDS),
        report_variable('SampledDataCtrlr', 'TxUpdatedMeasurands', MEASURANDS, 'MemberList', READ_WRITE,
                        values_list=MEASURANDS),
        report_variable('SampledDataCtrlr', 'TxUpdatedInterval', SAMPLED_METER_VALUES_INTERVAL, 'integer', READ_WRITE,
                        unit='s'),
        report_variable('SampledDataCtrlr', 'TxEndedMeasurands', MEASURANDS, 'MemberList', READ_WRITE,
                        values_list=MEASURANDS),
        report_variable('SampledDataCtrlr', 'TxEndedInterval', TX_ENDED_METER_VALUES_INTERVAL, 'integer', READ_WRITE,
                        unit='s'),
        report_variable('AlignedDataCtrlr', 'Measurands', MEASURANDS, 'MemberList', READ_WRITE,
                        values_list=MEASURANDS),
        report_variable('AlignedDataCtrlr', 'Interval', CLOCK_ALIGNED_METER_VALUES_INTERVAL, 'integer', READ_WRITE,
                        unit='s'),
        report_variable('AlignedDataCtrlr', 'SendDuringIdle', 'false', 'boolean', READ_WRITE),
        report_variable('AlignedDataCtrlr', 'TxEndedMeasurands', MEASURANDS, 'MemberList', READ_WRITE,
                        values_list=MEASURANDS),
        report_variable('AlignedDataCtrlr', 'TxEndedInterval', CLOCK_ALIGNED_METER_VALUES_INTERVAL, 'integer',
                        READ_WRITE, unit='s'),
        # Smart Charging
        report_variable('SmartChargingCtrlr', 'ProfileStackLevel', '10', 'integer'),
        report_variable('SmartChargingCtrlr', 'RateUnit', 'A,W', 'MemberList', values_list='A,W'),
        report_variable('SmartChargingCtrlr', 'PeriodsPerSchedule', '24', 'integer'),
        report_variable('SmartChargingCtrlr', 'Entries', '0', 'integer', instance='ChargingProfiles', max_limit=10),
        report_variable('SmartChargingCtrlr', 'LimitChangeSignificance', '1.0', 'decimal', READ_WRITE),
        # Tariff & Cost
        report_variable('TariffCostCtrlr', 'TariffFallbackMessage', 'Tariff information is not available', 'string',
                        READ_WRITE, max_limit=255),
        report_variable('TariffCostCtrlr', 'TotalCostFallbackMessage', 'Cost information is not available', 'string',
                        READ_WRITE, max_limit=255),
        report_variable('TariffCostCtrlr', 'Currency', 'EUR', 'string', READ_WRITE, max_limit=3),
        # Diagnostics
        report_variable('MonitoringCtrlr', 'ItemsPerMessage', '10', 'integer', instance='SetVariableMonitoring'),
        report_variable('MonitoringCtrlr', 'BytesPerMessage', '4096', 'integer', instance='SetVariableMonitoring'),
        # Display Message
        report_variable('DisplayMessageCtrlr', 'DisplayMessages', '0', 'integer', max_limit=10),
        report_variable('DisplayMessageCtrlr', 'SupportedFormats', 'ASCII,HTML,URI,UTF8', 'MemberList',
                        values_list='ASCII,HTML,URI,UTF8'),
        report_variable('DisplayMessageCtrlr', 'SupportedPriorities', 'AlwaysFront,InFront,NormalCycle', 'MemberList',
                        values_list='AlwaysFront,InFront,NormalCycle'),
        # ISO 15118
        report_variable('ISO15118Ctrlr', 'ContractValidationOffline', 'true', 'boolean', READ_WRITE),
        # Charging Infrastructure: the station
        report_variable('ChargingStation', 'Available', 'true', 'boolean'),
        report_variable('ChargingStation', 'AvailabilityState', 'Available', 'OptionList',
                        values_list=AVAILABILITY_STATES),
        report_variable('ChargingStation', 'SupplyPhases', CONFIGURED_NUMBER_PHASES, 'integer'),
        report_variable('ChargingStation', 'AllowNewSessionsPendingFirmwareUpdate', 'false', 'boolean', READ_WRITE),
    ]
    # Charging Infrastructure: each EVSE (on tier evse.id) and its connector (on tier evse.id, evse.connectorId)
    for evse_id in range(1, CONFIGURED_NUMBER_OF_EVSES + 1):
        evse = {'id': evse_id}
        connector = {'id': evse_id, 'connector_id': CONFIGURED_CONNECTOR_ID}
        model += [
            report_variable('EVSE', 'Available', 'true', 'boolean', evse=evse),
            report_variable('EVSE', 'AvailabilityState', 'Available', 'OptionList', evse=evse,
                            values_list=AVAILABILITY_STATES),
            report_variable('EVSE', 'SupplyPhases', CONFIGURED_NUMBER_PHASES, 'integer', evse=evse),
            report_variable('EVSE', 'Power', '0', 'decimal', evse=evse, unit='W', max_limit=22080),
            report_variable('Connector', 'Available', 'true', 'boolean', evse=connector),
            report_variable('Connector', 'AvailabilityState', 'Available', 'OptionList', evse=connector,
                            values_list=AVAILABILITY_STATES),
            report_variable('Connector', 'ConnectorType', CONFIGURED_CONNECTOR_TYPE, 'string', evse=connector),
            report_variable('Connector', 'SupplyPhases', CONFIGURED_NUMBER_PHASES, 'integer', evse=connector),
        ]
    return model


def configuration_inventory(security_profile):
    """The component-variables that can be set by the operator: the ReadWrite variables of the device model."""
    return [report for report in device_model(security_profile)
            if report['variable_attribute'][0]['mutability'] == READ_WRITE]


@pytest.mark.asyncio
@pytest.mark.parametrize("connection", [(BASIC_AUTH_CP, get_basic_auth_headers(BASIC_AUTH_CP, BASIC_AUTH_CP_PASSWORD))],
                         indirect=True)
async def test_tc_b_12(connection):
    """Get Base Report - ConfigurationInventory: the CSMS requests a ConfigurationInventory report."""
    cp = TziChargePoint(BASIC_AUTH_CP, connection)
    start_task = asyncio.create_task(cp.start())

    # Manual Action:
    # 1. Manually instruct CSMS to retrieve a ConfigurationInventory report.
    # 2. Test System responds with: GetBaseReportResponse (status Accepted)
    await cp.wait_for_request(cp._received_get_base_report, get_base_report(BASIC_AUTH_CP, "ConfigurationInventory"))

    # Tool validations step 1: GetBaseReportRequest with requestId an integer value >= 0, reportBase
    # ConfigurationInventory
    request_id = cp._get_base_report_data['request_id']
    report_base = cp._get_base_report_data['report_base']
    assert isinstance(request_id, int) and request_id >= 0, \
        f"Expected GetBaseReportRequest.requestId an integer >= 0, got {request_id!r}"
    assert report_base == 'ConfigurationInventory', \
        f"Expected GetBaseReportRequest.reportBase ConfigurationInventory, got {report_base}"

    # The report (B07.FR.03, B07.FR.04, B07.FR.07, B07.FR.10): all component-variables that can be set by the operator
    # including their VariableCharacteristics, in one NotifyReportRequest with the requestId of the request and seqNo
    # 0. Post scenario validation (manual): the CSMS receives it and is able to show the configuration inventory to an
    # operator.
    report_data = configuration_inventory(cp.security_profile())
    await cp.send_notify_report(request_id=request_id, seq_no=0, report_data=report_data, tbc=False)
    logging.info(f"Post scenario validation (manual): the CSMS shows the configuration inventory of "
                 f"{len(report_data)} component-variables, requestId {request_id}")

    await cp.stop_when_quiet(start_task)
