"""Turns docking results into FHIR R4 Observations and sends them to the EMR.

One Observation per ranked compound. The fhir.resources library validates
every resource against the R4 specification before it leaves this process,
so a malformed resource fails here rather than at the server.

Besides the results themselves this module puts two supporting resources on
the server: the patient the event names, so the subject reference resolves
and a search by patient finds the results, and the CodeSystem that defines
our local codes, so a receiving system can look up what they mean.
"""
import json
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
CODE_SYSTEM_ID = "gendock-docking"

DISCLAIMER = ("Computational prediction from automated molecular docking. "
              "Research use only, not validated for clinical decision making.")

HEADERS = {"Content-Type": "application/fhir+json",
           "Accept": "application/fhir+json"}

# Every local code we use, with what it means. A code whose definition is not
# published is opaque to the receiver, which defeats the point of putting it
# into a standard resource in the first place.
CONCEPTS = [
    ("binding-affinity", "Predicted binding affinity",
     "Binding energy predicted by molecular docking, in kcal/mol. "
     "A more negative value means a better predicted fit."),
    ("ligand", "Docked compound",
     "Name or identifier of the compound that was docked."),
    ("rank", "Rank within the screening run",
     "Position of this compound in the run, best predicted affinity first."),
    ("target-structure", "Target structure",
     "Protein Data Bank identifier of the receptor structure used."),
    ("triggering-variant", "Triggering variant",
     "Gene and variant of the genomic finding that started the run."),
]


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


def code_system():
    """Our local codes, as a resource the server can hand to anyone."""
    return {
        "resourceType": "CodeSystem",
        "id": CODE_SYSTEM_ID,
        "url": SYSTEM,
        "version": "1.0.0",
        "name": "GenDockDockingCodes",
        "title": "GEN-DOCK docking result codes",
        "status": "active",
        "experimental": True,
        "publisher": "UAS Technikum Wien, GEN-DOCK student project",
        "description": (
            "Codes for the results of automated molecular docking. No LOINC "
            "concept covers a value computed by docking software, so this "
            "project defines its own and publishes them here."),
        "caseSensitive": True,
        "content": "complete",
        "count": len(CONCEPTS),
        "concept": [{"code": code, "display": display, "definition": definition}
                    for code, display, definition in CONCEPTS],
    }


def patient(reference):
    """A stand-in for the invented patient the event names.

    The event carries an identifier and nothing else. Without a Patient
    resource the subject reference points at nothing and a search by patient
    finds nothing, so we create one and mark it as not a real person.
    """
    patient_id = reference.split("/")[-1]
    return {
        "resourceType": "Patient",
        "id": patient_id,
        "active": True,
        "identifier": [{"system": f"{SYSTEM}/patient", "value": patient_id}],
        "name": [{"use": "anonymous", "family": "Synthetic", "given": [patient_id]}],
    }


def put(resource):
    """Write a resource at a known id. Running it again changes nothing."""
    url = f"{config.FHIR_BASE_URL}/{resource['resourceType']}/{resource['id']}"
    response = requests.put(url, data=json.dumps(resource),
                            headers=HEADERS, timeout=30)
    response.raise_for_status()
    return resource["id"]


def prepare(patient_reference):
    """Put everything the Observations point at on the server, first."""
    put(code_system())
    put(patient(patient_reference))
    log.info("code system and patient %s are on the server", patient_reference)


def upload(observations):
    """POST each one. The server is a FHIR R4 server, ours or the hospital's."""
    uploaded = []
    for observation in observations:
        response = requests.post(
            f"{config.FHIR_BASE_URL}/Observation",
            data=observation.json(),
            headers=HEADERS,
            timeout=30,
        )
        response.raise_for_status()
        uploaded.append(response.json()["id"])
    log.info("uploaded %d observations", len(uploaded))
    return uploaded


def results_for(patient_reference):
    """What the EMR gives back when somebody looks this patient up."""
    response = requests.get(
        f"{config.FHIR_BASE_URL}/Observation",
        params={"subject": patient_reference,
                "code": f"{SYSTEM}|binding-affinity",
                "_count": 100},
        headers={"Accept": "application/fhir+json"},
        timeout=30,
    )
    response.raise_for_status()
    bundle = response.json()
    return [entry["resource"] for entry in bundle.get("entry", [])]


def server_rejects(observation):
    """Ask the server itself to judge the resource.

    Our library already checks it against R4, but the server is the one that
    has to accept it. Returns the issues the server calls errors, so an empty
    list means it passed.
    """
    response = requests.post(
        f"{config.FHIR_BASE_URL}/Observation/$validate",
        data=observation.json(),
        headers=HEADERS,
        timeout=30,
    )
    outcome = response.json()
    return [issue for issue in outcome.get("issue", [])
            if issue.get("severity") in ("error", "fatal")]


def publish(ranked, target, patient_id, event_id):
    observations = [build(hit, target, patient_id, event_id) for hit in ranked]
    log.info("%d observations validated against FHIR R4", len(observations))
    prepare(patient_id)
    return upload(observations)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from services.pipeline import docking

    target = config.load_target(sys.argv[1])
    publish(docking.run(target), target, "Patient/demo-001", "evt-manual")
