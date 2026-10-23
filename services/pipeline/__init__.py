"""The pipeline, start to finish.

Four steps, each in its own module. This file is only the order they run in.
"""
import logging

log = logging.getLogger("pipeline")


def run_pipeline(target, patient_id, event_id):
    from services.fhir_mapper import mapper
    from services.pipeline import docking

    log.info("running %s for %s", target["name"], patient_id)
    ranked = docking.run(target)                      # prep, dock, rank
    mapper.publish(ranked, target, patient_id, event_id)   # map, validate, upload
    return ranked
