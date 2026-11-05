"""The trigger must fire on the right variants and nothing else."""
import pytest

from services import config
from services.trigger.events import VariantEvent, decide


def test_known_variant_matches_a_target():
    assert config.find_target("BRAF", "p.Val600Glu")["name"] == "braf_v600e"


def test_alias_matches_the_same_target():
    assert config.find_target("BRAF", "V600E")["name"] == "braf_v600e"


def test_gene_is_case_insensitive():
    assert config.find_target("braf", "p.Val600Glu") is not None


@pytest.mark.parametrize("gene,variant", [
    ("TP53", "p.Arg175His"),      # gene we have no structure for
    ("BRAF", "p.Lys601Glu"),      # right gene, different variant
    ("", ""),
])
def test_unknown_variants_do_not_match(gene, variant):
    assert config.find_target(gene, variant) is None


def test_valid_event_is_accepted():
    event = VariantEvent(**{
        "eventId": "evt-1", "timestamp": "2026-11-07T10:00:00Z",
        "patientId": "Patient/demo-001", "gene": "BRAF",
        "variant": "p.Val600Glu", "source": "HIS-simulator",
    })
    assert event.gene == "BRAF"


@pytest.mark.parametrize("payload", [
    b"not json at all",
    b'{"eventId": "evt-1"}',                       # missing required fields
    b'{"eventId": 1, "timestamp": null}',
])
def test_malformed_messages_are_rejected(payload):
    assert decide(payload) == (None, None)
