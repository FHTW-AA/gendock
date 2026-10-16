"""What counts as a valid event, and which target it belongs to.

Kept apart from the MQTT wiring so it can be tested without a broker.
"""
import json
import logging

from pydantic import BaseModel, ValidationError

from services import config

log = logging.getLogger("trigger")


class VariantEvent(BaseModel):
    """The contract with the hospital system. Anything else is rejected."""
    eventId: str
    timestamp: str
    patientId: str
    gene: str
    variant: str
    source: str = "unknown"


def parse(payload: bytes):
    """Returns an event, or None if the message is not one we can use."""
    try:
        return VariantEvent(**json.loads(payload))
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        log.warning("rejected malformed message: %s", exc)
        return None


def decide(payload: bytes):
    """Returns (event, target). target is None when we should do nothing."""
    event = parse(payload)
    if event is None:
        return None, None

    target = config.find_target(event.gene, event.variant)
    if target is None:
        log.info("%s no target for %s %s, ignoring",
                 event.eventId, event.gene, event.variant)
    return event, target
