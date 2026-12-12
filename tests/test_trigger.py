"""The trigger must fire on the right variants and nothing else.

Goal 3 asks for this to be checked with at least twenty messages. Publishing
twenty messages through a running broker is slow and needs the whole stack
up, which is why only three were ever sent by hand. The decision itself is a
pure function though: decide() takes the raw bytes of a message and answers
which target they name, if any. The corpus below goes through that function
directly, so the check is fast, repeatable and runs in CI.

Three outcomes are kept apart on purpose, because the goal keeps them apart:
a message that starts a run, a well formed message about something we have
no target for, and a message that is broken.
"""
import json

import pytest

from services import config
from services.trigger.events import VariantEvent, decide


def message(**overrides):
    """A well formed event, with the given fields replaced."""
    event = {
        "eventId": "evt-0000",
        "timestamp": "2026-11-07T10:00:00Z",
        "patientId": "Patient/demo-001",
        "gene": "BRAF",
        "variant": "p.Val600Glu",
        "source": "HIS-simulator",
    }
    event.update(overrides)
    return json.dumps(event).encode()


# Messages that must start a docking run, and the target each one names.
# Every configured target is covered by its HGVS name, its aliases and a
# different letter case, because a hospital system is not going to spell
# things the way our YAML happens to.
SHOULD_START = [
    ("BRAF HGVS",            message(gene="BRAF", variant="p.Val600Glu"),      "braf_v600e"),
    ("BRAF short alias",     message(gene="BRAF", variant="V600E"),            "braf_v600e"),
    ("BRAF protein alias",   message(gene="BRAF", variant="p.V600E"),          "braf_v600e"),
    ("BRAF lowercase gene",  message(gene="braf", variant="p.Val600Glu"),      "braf_v600e"),
    ("BRAF lowercase alias", message(gene="BRAF", variant="v600e"),            "braf_v600e"),
    ("EGFR HGVS",            message(gene="EGFR", variant="p.Leu858Arg"),      "egfr_l858r"),
    ("EGFR short alias",     message(gene="EGFR", variant="L858R"),            "egfr_l858r"),
    ("EGFR protein alias",   message(gene="EGFR", variant="p.L858R"),          "egfr_l858r"),
    ("EGFR lowercase gene",  message(gene="egfr", variant="L858R"),            "egfr_l858r"),
    ("Mpro wildtype",        message(gene="SARS-CoV-2 3CLpro", variant="wildtype"),       "sars2_mpro"),
    ("Mpro alias",           message(gene="SARS-CoV-2 3CLpro", variant="Mpro"),           "sars2_mpro"),
    ("Mpro long alias",      message(gene="SARS-CoV-2 3CLpro", variant="main protease"),  "sars2_mpro"),
    ("Mpro lowercase gene",  message(gene="sars-cov-2 3clpro", variant="wildtype"),       "sars2_mpro"),
]

# Messages we understand perfectly well and still do nothing about, because
# no target is configured for them. These are the dangerous ones: a trigger
# that fires on everything is not a trigger.
SHOULD_NOT_START = [
    ("gene with no structure",    message(gene="TP53", variant="p.Arg175His")),
    ("right gene, other variant", message(gene="BRAF", variant="p.Lys601Glu")),
    ("right gene, near miss",     message(gene="BRAF", variant="V600K")),
    ("unsupported EGFR variant",  message(gene="EGFR", variant="exon19del")),
    ("gene not configured",       message(gene="KRAS", variant="p.Gly12Cys")),
    ("unsupported Mpro variant",  message(gene="SARS-CoV-2 3CLpro", variant="delta")),
    ("misspelled gene",           message(gene="BRAF1", variant="p.Val600Glu")),
    ("empty gene and variant",    message(gene="", variant="")),
    ("gene without variant",      message(gene="BRAF", variant="")),
    ("variant without gene",      message(gene="", variant="p.Val600Glu")),
]

# Messages that are not events at all. Nothing may start, and nothing may
# crash: the service has to survive whatever arrives on the topic.
MALFORMED = [
    ("not json",            b"not json at all"),
    ("empty payload",       b""),
    ("truncated json",      b'{"eventId": "evt-1", "gene":'),
    ("json array",          b'["evt-1", "BRAF"]'),
    ("json string",         b'"just a string"'),
    ("json number",         b"42"),
    ("missing most fields", b'{"eventId": "evt-1"}'),
    ("wrong types",         b'{"eventId": 1, "timestamp": null}'),
    ("null gene",           b'{"eventId": "evt-1", "timestamp": "2026-11-07T10:00:00Z",'
                            b' "patientId": "Patient/demo-001", "gene": null, "variant": "V600E"}'),
    ("gene field missing",  b'{"eventId": "evt-1", "timestamp": "2026-11-07T10:00:00Z",'
                            b' "patientId": "Patient/demo-001", "variant": "V600E"}'),
    ("patient missing",     b'{"eventId": "evt-1", "timestamp": "2026-11-07T10:00:00Z",'
                            b' "gene": "BRAF", "variant": "V600E"}'),
]


def test_the_corpus_is_at_least_as_large_as_the_goal_requires():
    """Goal 3 names a number, so the number is checked here and not by hand."""
    total = len(SHOULD_START) + len(SHOULD_NOT_START) + len(MALFORMED)
    assert total >= 20, f"goal 3 asks for at least 20 messages, corpus has {total}"


@pytest.mark.parametrize("label,payload,expected",
                         SHOULD_START, ids=[case[0] for case in SHOULD_START])
def test_supported_variants_start_a_run(label, payload, expected):
    event, target = decide(payload)
    assert event is not None, "a valid message must parse"
    assert target is not None, "a supported variant must find its target"
    assert target["name"] == expected


@pytest.mark.parametrize("label,payload",
                         SHOULD_NOT_START, ids=[case[0] for case in SHOULD_NOT_START])
def test_other_variants_start_nothing(label, payload):
    event, target = decide(payload)
    assert event is not None, "the message itself is valid, it just has no target"
    assert target is None


@pytest.mark.parametrize("label,payload",
                         MALFORMED, ids=[case[0] for case in MALFORMED])
def test_broken_messages_start_nothing(label, payload):
    assert decide(payload) == (None, None)


def test_every_configured_target_is_covered_by_the_corpus():
    """A target nobody tests is a target nobody knows is wired up."""
    tested = {expected for _, _, expected in SHOULD_START}
    configured = {target["name"] for target in config.load_targets()}
    assert configured == tested, f"not covered: {configured - tested}"


def test_every_alias_in_every_target_resolves():
    """Aliases are free to add and easy to typo, so check them all."""
    for target in config.load_targets():
        for alias in [target["variant"]] + list(target.get("aliases") or []):
            found = config.find_target(target["gene"], alias)
            assert found is not None, f"{target['name']}: alias {alias!r} matches nothing"
            assert found["name"] == target["name"]


def test_a_valid_event_keeps_its_fields():
    event = VariantEvent(**json.loads(message()))
    assert event.gene == "BRAF"
    assert event.patientId == "Patient/demo-001"
    assert event.source == "HIS-simulator"


def test_source_is_optional():
    """Everything else is a contract with the sender. This one has a default."""
    payload = json.loads(message())
    del payload["source"]
    assert VariantEvent(**payload).source == "unknown"
