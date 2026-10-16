"""Listens for genomic findings and starts a docking run when one matches."""
import logging
import time

import paho.mqtt.client as mqtt

from services import config
from services.trigger.events import decide

log = logging.getLogger("trigger")


def handle(payload: bytes):
    event, target = decide(payload)
    if target is None:
        return None

    log.info("%s matched target %s, starting pipeline", event.eventId, target["name"])
    started = time.monotonic()

    from services.pipeline import run_pipeline      # imported late, it is heavy
    run_pipeline(target, event.patientId, event.eventId)

    log.info("%s pipeline finished in %.1fs", event.eventId, time.monotonic() - started)
    return target


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = lambda c, *_: (
        c.subscribe(config.MQTT_TOPIC),
        log.info("subscribed to %s", config.MQTT_TOPIC),
    )
    client.on_message = lambda c, u, msg: handle(msg.payload)

    client.connect(config.MQTT_HOST, config.MQTT_PORT)
    log.info("waiting for events")
    client.loop_forever()


if __name__ == "__main__":
    main()
