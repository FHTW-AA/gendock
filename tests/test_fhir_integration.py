"""The FHIR side against a real server, not a stub.

test_fhir.py checks that we build a valid resource. These tests check the
part that cannot be checked offline: that a conformant FHIR server accepts
what we send, and that the results can be found again afterwards.

They need the EMR running:

    docker compose up -d emr

Without it every test here is skipped, so the normal test run stays offline.
"""
import uuid

import pytest
import requests

from services import config
from services.fhir_mapper import mapper

HITS = [
    {"ligand": "vemurafenib", "affinity": -9.8, "rank": 1},
    {"ligand": "dabrafenib", "affinity": -9.1, "rank": 2},
    {"ligand": "caffeine", "affinity": -4.3, "rank": 3},
]


def server_is_up():
    try:
        return requests.get(f"{config.FHIR_BASE_URL}/metadata",
                            timeout=3).status_code == 200
    except requests.RequestException:
        return False


pytestmark = pytest.mark.skipif(
    not server_is_up(),
    reason=f"no FHIR server at {config.FHIR_BASE_URL}; "
           f"start one with: docker compose up -d emr")


@pytest.fixture(scope="module")
def run():
    """One screening run, published once and then inspected by every test.

    A fresh patient per run, so repeated runs do not read each other's
    results back.
    """
    target = config.load_target("braf_v600e")
    patient = f"Patient/test-{uuid.uuid4().hex[:8]}"
    event = f"evt-{uuid.uuid4().hex[:8]}"
    created = mapper.publish(HITS, target, patient, event)
    return {"target": target, "patient": patient, "event": event, "created": created}


def test_the_server_accepts_every_observation(run):
    assert len(run["created"]) == len(HITS)
    assert all(run["created"])


def test_the_server_finds_no_fault_with_the_resource(run):
    """The official validator of the server itself, not our own library."""
    observation = mapper.build(HITS[0], run["target"], run["patient"], run["event"])
    assert mapper.server_rejects(observation) == []


def test_the_code_system_is_published(run):
    response = requests.get(
        f"{config.FHIR_BASE_URL}/CodeSystem/{mapper.CODE_SYSTEM_ID}", timeout=30)
    assert response.status_code == 200
    published = {concept["code"] for concept in response.json()["concept"]}
    assert published == {code for code, _, _ in mapper.CONCEPTS}


def test_the_patient_reference_resolves(run):
    """Without this the subject of every result points at nothing."""
    response = requests.get(f"{config.FHIR_BASE_URL}/{run['patient']}", timeout=30)
    assert response.status_code == 200


def test_results_come_back_when_the_patient_is_looked_up(run):
    found = mapper.results_for(run["patient"])
    assert len(found) == len(HITS)

    identifiers = {entry["identifier"][0]["value"] for entry in found}
    assert identifiers == {f"{run['event']}-{hit['rank']}" for hit in HITS}


def test_the_ranking_survives_the_round_trip(run):
    """What the clinician reads has to be what the docking run produced."""
    found = mapper.results_for(run["patient"])

    by_rank = {}
    for entry in found:
        components = {component["code"]["coding"][0]["code"]: component
                      for component in entry["component"]}
        by_rank[components["rank"]["valueInteger"]] = {
            "ligand": components["ligand"]["valueString"],
            "affinity": float(entry["valueQuantity"]["value"]),
            "unit": entry["valueQuantity"]["code"],
        }

    for hit in HITS:
        assert by_rank[hit["rank"]]["ligand"] == hit["ligand"]
        assert by_rank[hit["rank"]]["affinity"] == hit["affinity"]
        assert by_rank[hit["rank"]]["unit"] == "kcal/mol"

    affinities = [by_rank[rank]["affinity"] for rank in sorted(by_rank)]
    assert affinities == sorted(affinities), "rank 1 must be the best score"
