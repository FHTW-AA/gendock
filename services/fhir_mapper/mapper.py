"""Turns docking results into FHIR R4 Observations and sends them to the EMR.

One Observation per ranked compound. The fhir.resources library validates
every resource against the R4 specification before it leaves this process,
so a malformed resource fails here rather than at the server.
"""
import logging
import sys
from datetime import datetime, timezone

import requests
from fhir.resources.observation import Observation

from services import config

log = logging.getLogger("fhir")

# No LOINC code exists for a docking score, so we define our own and say so.
# Using a real LOINC code for something it does not mean would be worse.
SYSTEM = "http://gendock.technikum-wien.at/CodeSystem/docking"

DISCLAIMER = ("Computational prediction from automated molecular docking. "
              "Research use only, not validated for clinical decision making.")


def build(hit, target, patient_id, event_id):
    """One ranked compound becomes one Observation."""
    resource = {
        "resourceType": "Observation",
        "status": "final",
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "laboratory",
            }],
        }],
        "code": {
            "coding": [{"system": SYSTEM, "code": "binding-affinity",
                        "display": "Predicted binding affinity"}],
            "text": "Predicted binding affinity",
        },
        "subject": {"reference": patient_id},
        "effectiveDateTime": datetime.now(timezone.utc).isoformat(),
        "valueQuantity": {
            "value": hit["affinity"],
            "unit": "kcal/mol",
            "system": "http://unitsofmeasure.org",   # UCUM
            "code": "kcal/mol",
        },
        "component": [
            {"code": {"coding": [{"system": SYSTEM, "code": "ligand"}]},
             "valueString": hit["ligand"]},
            {"code": {"coding": [{"system": SYSTEM, "code": "rank"}]},
             "valueInteger": hit["rank"]},
            {"code": {"coding": [{"system": SYSTEM, "code": "target-structure"}]},
             "valueString": target["pdb_id"]},
            {"code": {"coding": [{"system": SYSTEM, "code": "triggering-variant"}]},
             "valueString": f"{target['gene']} {target['variant']}"},
        ],
        "method": {"text": "AutoDock Vina 1.2.5"},
        "identifier": [{"system": SYSTEM, "value": f"{event_id}-{hit['rank']}"}],
        "note": [{"text": DISCLAIMER}],
    }
    return Observation(**resource)      # raises if it does not match R4


def upload(observations):
    """POST each one. The server is a FHIR R4 server, ours or the hospital's."""
    uploaded = []
    for observation in observations:
        response = requests.post(
            f"{config.FHIR_BASE_URL}/Observation",
            data=observation.model_dump_json(),
            headers={"Content-Type": "application/fhir+json"},
            timeout=30,
        )
        response.raise_for_status()
        uploaded.append(response.json()["id"])
    log.info("uploaded %d observations", len(uploaded))
    return uploaded


def publish(ranked, target, patient_id, event_id):
    observations = [build(hit, target, patient_id, event_id) for hit in ranked]
    log.info("%d observations validated against FHIR R4", len(observations))
    return upload(observations)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from services.pipeline import docking

    target = config.load_target(sys.argv[1])
    publish(docking.run(target), target, "Patient/demo-001", "evt-manual")
