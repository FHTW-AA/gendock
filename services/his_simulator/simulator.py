"""Pretends to be the hospital system.

Publishes genomic findings as JSON. Real patient data never enters this
project, so every patient here is invented.
"""
import argparse
import json
import logging
import time
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from services import config

log = logging.getLogger("his")

# Three should start a run, two should not. The two that should not are the
# point: a trigger that fires on everything is not a trigger.
EVENTS = [
    {"patientId": "Patient/demo-001", "gene": "BRAF", "variant": "p.Val600Glu"},
    {"patientId": "Patient/demo-002", "gene": "EGFR", "variant": "p.Leu858Arg"},
    {"patientId": "Patient/demo-003", "gene": "SARS-CoV-2 3CLpro", "variant": "wildtype"},
    {"patientId": "Patient/demo-004", "gene": "TP53", "variant": "p.Arg175His"},
    {"patientId": "Patient/demo-005", "gene": "BRAF", "variant": "p.Lys601Glu"},
]


def build(event):
    return {
        "eventId": f"evt-{uuid.uuid4().hex[:8]}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "HIS-simulator",
        **event,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="send one event and exit")
    parser.add_argument("--interval", type=float, default=30.0)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(config.MQTT_HOST, config.MQTT_PORT)
    client.loop_start()

    events = EVENTS[:1] if args.once else EVENTS
    for event in events:
        message = build(event)
        client.publish(config.MQTT_TOPIC, json.dumps(message))
        log.info("published %s %s %s", message["eventId"], message["gene"], message["variant"])
        if not args.once:
            time.sleep(args.interval)

    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()
