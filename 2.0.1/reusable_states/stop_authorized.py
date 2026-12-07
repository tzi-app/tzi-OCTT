"""
State               StopAuthorized
System under test   CSMS
Description         This state will simulate that the Charging Station is in a state where the charging session is
                    authorized to stop.
Before
    Configuration State: N/a
    Memory State: N/a
    Reusable State(s): If State is NOT EnergyTransferStarted then execute Reusable State EnergyTransferStarted

Main
Notes(s): The tool will wait for <Configured Transaction Duration> seconds

1. The Test System sends a TransactionEventRequest With triggerReason is StopAuthorized eventType is Updated
2. The CSMS responds with a TransactionEventResponse

Tool validations
* Step 2:
    Message: TransactionEventResponse
        - idTokenInfo.status must be Accepted

Post condition State is StopAuthorized
"""

import asyncio
import os

from ocpp.v201.call import TransactionEvent
from ocpp.v201.enums import (
    TransactionEventEnumType as TransactionEventType,
    TriggerReasonEnumType as TriggerReasonType,
)

from tzi_charge_point import CONFIGURED_CONNECTOR_ID, CONFIGURED_EVSE_ID, TziChargePoint
from utils import now_iso

TRANSACTION_DURATION = int(os.environ['TRANSACTION_DURATION'])


async def stop_authorized(cp: TziChargePoint, transaction_id: str, id_token_id: str, id_token_type: str,
                          evse_id: int = CONFIGURED_EVSE_ID, connector_id: int = CONFIGURED_CONNECTOR_ID):
    """Returns the TransactionEventResponse.

    transaction_id: the transaction of the EnergyTransferStarted state, which the caller has run before.
    id_token_id, id_token_type: the idToken that stops the authorization, the one the transaction was authorized with.
    The request carries it: the idToken "is required when the EV Driver ends authorization" (TransactionEventRequest),
    and E07.FR.02 has the station include it, so that the CSMS returns the idTokenInfo that step 2 validates.
    """
    # Notes(s): The tool will wait for <Configured Transaction Duration> seconds
    await asyncio.sleep(TRANSACTION_DURATION)

    # 1. The Test System sends a TransactionEventRequest With triggerReason is StopAuthorized, eventType is Updated
    # 2. The CSMS responds with a TransactionEventResponse
    response = await cp.send_transaction_event_request(TransactionEvent(
        event_type=TransactionEventType.updated,
        timestamp=now_iso(),
        trigger_reason=TriggerReasonType.stop_authorized,
        seq_no=cp.next_seq_no(),
        transaction_info={'transaction_id': transaction_id},
        id_token={'id_token': id_token_id, 'type': id_token_type},
        evse={'id': evse_id, 'connector_id': connector_id},
    ))
    assert response is not None, "No TransactionEventResponse"
    # Tool validation step 2: idTokenInfo.status must be Accepted. The request carries an idToken, so the CSMS sends
    # idTokenInfo (TransactionEventResponse: "Is required when the transactionEventRequest contained an idToken").
    assert response.id_token_info is not None, \
        "TransactionEventResponse has no idTokenInfo, which is required when the request has an idToken"
    assert response.id_token_info.status == 'Accepted', \
        f"Expected TransactionEventResponse.idTokenInfo.status Accepted, got {response.id_token_info.status}"
    return response
