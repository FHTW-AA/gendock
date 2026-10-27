"""Turns a list of compound names into docking-ready 3D structures.

We store names, not structures. SMILES come from PubChem and are cached, so
the repository holds no third party chemical data.
"""
import json
import logging
import subprocess
import sys

import requests
from rdkit import Chem
from rdkit.Chem import AllChem

from services import config

log = logging.getLogger("ligands")

PUBCHEM = ("https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
           "{name}/property/CanonicalSMILES/TXT")


def read_names(target_name):
    path = config.LIGAND_DIR / f"{target_name}.txt"
    lines = (line.strip() for line in path.read_text().splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def fetch_smiles(names):
    """One lookup per compound, cached on disk so we only ever ask once."""
    cache_path = config.WORK_DIR / "smiles_cache.json"
    config.WORK_DIR.mkdir(parents=True, exist_ok=True)
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}

    for name in names:
        if name in cache:
            continue
        response = requests.get(PUBCHEM.format(name=name), timeout=30)
        if response.ok:
            cache[name] = response.text.strip().splitlines()[0]
            log.info("fetched %s", name)
        else:
            log.warning("no SMILES for %s, skipping", name)

    cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True))
    return {n: cache[n] for n in names if n in cache}


def to_pdbqt(name, smiles, out_dir):
    """SMILES to a 3D structure Vina can read. RDKit does the chemistry."""
    out_path = out_dir / f"{name}.pdbqt"
    if out_path.exists():
        return out_path

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        log.warning("%s is not valid SMILES, skipping", name)
        return None

    mol = Chem.AddHs(mol)
    if AllChem.EmbedMolecule(mol, randomSeed=0xC0FFEE) != 0:
        log.warning("%s could not be embedded in 3D, skipping", name)
        return None
    AllChem.MMFFOptimizeMolecule(mol)

    sdf_path = out_dir / f"{name}.sdf"
    Chem.SDWriter(str(sdf_path)).write(mol)
    subprocess.run(["obabel", str(sdf_path), "-O", str(out_path)],
                   check=True, capture_output=True)
    return out_path


def prepare(target_name):
    """Returns [(compound name, pdbqt path)] for everything that worked."""
    out_dir = config.workdir(target_name) / "ligands"
    out_dir.mkdir(exist_ok=True)

    names = read_names(target_name)
    log.info("preparing %d compounds", len(names))

    prepared = []
    for name, smiles in fetch_smiles(names).items():
        path = to_pdbqt(name, smiles, out_dir)
        if path:
            prepared.append((name, path))

    log.info("%d of %d compounds ready", len(prepared), len(names))
    return prepared


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    prepare(sys.argv[1])
