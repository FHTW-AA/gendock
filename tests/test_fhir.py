"""Every Observation we build must be valid FHIR R4."""
import pytest

from services import config
from services.fhir_mapper.mapper import build

HIT = {"ligand": "vemurafenib", "affinity": -9.8, "rank": 1}


@pytest.fixture
def observation():
    target = config.load_target("braf_v600e")
    return build(HIT, target, "Patient/demo-001", "evt-test")


def test_resource_validates(observation):
    assert observation.resource_type == "Observation"
    assert observation.status == "final"


def test_affinity_is_carried_with_its_unit(observation):
    assert float(observation.valueQuantity.value) == -9.8
    assert observation.valueQuantity.code == "kcal/mol"
    assert observation.valueQuantity.system == "http://unitsofmeasure.org"


def test_patient_is_referenced(observation):
    assert observation.subject.reference == "Patient/demo-001"


def test_components_carry_ligand_rank_and_target(observation):
    values = {c.code.coding[0].code: c for c in observation.component}
    assert values["ligand"].valueString == "vemurafenib"
    assert values["rank"].valueInteger == 1
    assert values["target-structure"].valueString == "3OG7"


def test_a_disclaimer_is_always_attached(observation):
    assert "not validated for clinical" in observation.note[0].text


def test_serialises_to_json(observation):
    assert "kcal/mol" in observation.model_dump_json()
