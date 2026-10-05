"""Paths and target configuration. Everything else imports from here."""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TARGET_DIR = ROOT / "targets"
LIGAND_DIR = ROOT / "ligands"
WORK_DIR = Path(os.getenv("WORK_DIR", ROOT / "work"))

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "his/genomics/variant-detected")
FHIR_BASE_URL = os.getenv("FHIR_BASE_URL", "http://localhost:8080/fhir")
VINA_EXHAUSTIVENESS = int(os.getenv("VINA_EXHAUSTIVENESS", "8"))
TOP_N = int(os.getenv("TOP_N", "10"))


def load_targets():
    """Every YAML in targets/ becomes one dict. Adding a file adds a target."""
    return [yaml.safe_load(p.read_text()) for p in sorted(TARGET_DIR.glob("*.yaml"))]


def load_target(name):
    return yaml.safe_load((TARGET_DIR / f"{name}.yaml").read_text())


def find_target(gene, variant):
    """The matching rule, in one place. Returns None when we have no target."""
    for target in load_targets():
        if target["gene"].upper() != gene.upper():
            continue
        known = [target["variant"]] + list(target.get("aliases") or [])
        if any(variant.lower() == k.lower() for k in known):
            return target
    return None


def workdir(target_name):
    d = WORK_DIR / target_name
    d.mkdir(parents=True, exist_ok=True)
    return d
