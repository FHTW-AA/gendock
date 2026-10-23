"""Turns a PDB ID into a docking-ready receptor and a search box.

No manual steps. The box comes from wherever the co-crystallised ligand
sits, which is by definition the pocket we care about.
"""
import logging
import subprocess
import sys
from collections import defaultdict

import requests

from services import config

log = logging.getLogger("receptor")

PDB_URL = "https://files.rcsb.org/download/{pdb_id}.pdb"

# Solvent, buffers, cryoprotectants and ions. Present in almost every
# structure, never the thing we want to dock against.
NOT_A_LIGAND = {
    "HOH", "WAT", "DOD", "SO4", "PO4", "GOL", "EDO", "PEG", "ACT", "DMS",
    "MPD", "TRS", "EPE", "FMT", "NO3", "CO3", "BME", "IMD", "CIT", "MES",
    "NA", "CL", "MG", "ZN", "CA", "K", "MN", "FE", "NI", "CU", "CD", "BR", "IOD",
}


def download(pdb_id, out_path):
    if out_path.exists():
        log.info("%s already downloaded", pdb_id)
        return out_path
    log.info("downloading %s from RCSB", pdb_id)
    response = requests.get(PDB_URL.format(pdb_id=pdb_id), timeout=60)
    response.raise_for_status()
    out_path.write_text(response.text)
    return out_path


def _coords(line):
    return (float(line[30:38]), float(line[38:46]), float(line[46:54]))


def find_reference_ligand(pdb_text, chain, forced_code=None):
    """The biggest HETATM residue that is not solvent. That is the drug."""
    residues = defaultdict(list)
    for line in pdb_text.splitlines():
        if not line.startswith("HETATM"):
            continue
        code = line[17:20].strip()
        if code in NOT_A_LIGAND:
            continue
        if chain and line[21].strip() not in ("", chain):
            continue
        residues[(code, line[22:26].strip())].append(_coords(line))

    if not residues:
        raise RuntimeError("no co-crystallised ligand found, set ligand_code by hand")

    if forced_code:
        matches = {k: v for k, v in residues.items() if k[0] == forced_code}
        if not matches:
            raise RuntimeError(f"ligand_code {forced_code} not in structure")
        residues = matches

    key = max(residues, key=lambda k: len(residues[k]))
    log.info("reference ligand %s with %d atoms", key[0], len(residues[key]))
    return key[0], residues[key]


def box_from(atoms, padding):
    """Centre on the ligand, size it to cover the ligand plus some room."""
    xs, ys, zs = zip(*atoms)
    centre = [(min(v) + max(v)) / 2 for v in (xs, ys, zs)]
    size = [max(max(v) - min(v) + 2 * padding, 15.0) for v in (xs, ys, zs)]
    return {
        "center_x": round(centre[0], 3), "center_y": round(centre[1], 3),
        "center_z": round(centre[2], 3),
        "size_x": round(size[0], 3), "size_y": round(size[1], 3),
        "size_z": round(size[2], 3),
    }


def strip_to_protein(pdb_text, chain):
    """Keep the protein, drop water, ligands and alternate conformations."""
    kept = []
    for line in pdb_text.splitlines():
        if not line.startswith("ATOM"):
            continue
        if chain and line[21].strip() not in ("", chain):
            continue
        if line[16] not in (" ", "A"):   # altLoc, keep the first one only
            continue
        kept.append(line)
    kept.append("END")
    return "\n".join(kept)


def to_pdbqt(pdb_path, pdbqt_path):
    """Open Babel adds hydrogens at pH 7.4 and writes the format Vina wants."""
    subprocess.run(
        ["obabel", str(pdb_path), "-O", str(pdbqt_path), "-xr", "-p", "7.4"],
        check=True, capture_output=True,
    )
    return pdbqt_path


def prepare(target):
    """Download, clean, convert, and work out the box. Returns both."""
    work = config.workdir(target["name"])
    raw = download(target["pdb_id"], work / f"{target['pdb_id']}.pdb")
    text = raw.read_text()
    chain = target.get("chain")

    _, ligand_atoms = find_reference_ligand(text, chain, target.get("ligand_code"))
    box = box_from(ligand_atoms, target.get("box_padding", 5.0))

    protein = work / "receptor.pdb"
    protein.write_text(strip_to_protein(text, chain))
    pdbqt = to_pdbqt(protein, work / "receptor.pdbqt")

    log.info("receptor ready, box centre (%.1f %.1f %.1f)",
             box["center_x"], box["center_y"], box["center_z"])
    return pdbqt, box


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    prepare(config.load_target(sys.argv[1]))
