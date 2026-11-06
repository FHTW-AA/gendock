"""Box geometry and PDB parsing, with no network and no Vina."""
from services.pipeline.receptor import box_from, find_reference_ligand, strip_to_protein

# Two protein atoms, one water, four atoms of a ligand called LIG.
SAMPLE = "\n".join([
    "ATOM      1  N   ALA A   1      10.000  10.000  10.000  1.00  0.00           N",
    "ATOM      2  CA  ALA A   1      11.000  10.000  10.000  1.00  0.00           C",
    "HETATM    3  O   HOH A 100      50.000  50.000  50.000  1.00  0.00           O",
    "HETATM    4  C1  LIG A 200       0.000   0.000   0.000  1.00  0.00           C",
    "HETATM    5  C2  LIG A 200       2.000   0.000   0.000  1.00  0.00           C",
    "HETATM    6  C3  LIG A 200       0.000   4.000   0.000  1.00  0.00           C",
    "HETATM    7  C4  LIG A 200       0.000   0.000   6.000  1.00  0.00           C",
])


def test_water_is_not_mistaken_for_the_ligand():
    code, atoms = find_reference_ligand(SAMPLE, "A")
    assert code == "LIG"
    assert len(atoms) == 4


def test_box_is_centred_on_the_ligand():
    _, atoms = find_reference_ligand(SAMPLE, "A")
    box = box_from(atoms, padding=5.0)
    assert (box["center_x"], box["center_y"], box["center_z"]) == (1.0, 2.0, 3.0)


def test_box_has_a_sensible_minimum_size():
    _, atoms = find_reference_ligand(SAMPLE, "A")
    box = box_from(atoms, padding=5.0)
    assert all(box[f"size_{axis}"] >= 15.0 for axis in "xyz")


def test_only_protein_atoms_survive_stripping():
    lines = strip_to_protein(SAMPLE, "A").splitlines()
    assert all(line.startswith("ATOM") for line in lines if line != "END")
    assert len(lines) == 3   # two atoms plus END
