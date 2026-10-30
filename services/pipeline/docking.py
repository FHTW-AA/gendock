"""Runs AutoDock Vina over a ligand library and ranks what comes out.

Vina does the docking and the scoring. We hand it a receptor, a box and a
ligand, and read back one number: the predicted binding affinity in
kcal/mol. More negative means a better predicted fit.
"""
import logging
import sys
from concurrent.futures import ProcessPoolExecutor

from vina import Vina

from services import config
from services.pipeline import ligands, receptor

log = logging.getLogger("docking")


def dock_one(args):
    """One ligand, one score. Separate process so we can run them in parallel."""
    name, ligand_path, receptor_path, box = args
    try:
        engine = Vina(sf_name="vina", verbosity=0)
        engine.set_receptor(str(receptor_path))
        engine.set_ligand_from_file(str(ligand_path))
        engine.compute_vina_maps(
            center=[box["center_x"], box["center_y"], box["center_z"]],
            box_size=[box["size_x"], box["size_y"], box["size_z"]],
        )
        engine.dock(exhaustiveness=config.VINA_EXHAUSTIVENESS, n_poses=5)
        affinity = float(engine.energies(n_poses=1)[0][0])
        log.info("%-16s %6.2f kcal/mol", name, affinity)
        return {"ligand": name, "affinity": affinity}
    except Exception as exc:                      # one bad ligand must not stop the run
        log.warning("%s failed to dock: %s", name, exc)
        return None


def rank(results, top_n=None):
    """Best first. Vina affinities are negative, so ascending is best first."""
    ranked = sorted((r for r in results if r), key=lambda r: r["affinity"])
    for position, result in enumerate(ranked, start=1):
        result["rank"] = position
    return ranked[: top_n or config.TOP_N]


def run(target):
    receptor_path, box = receptor.prepare(target)
    library = ligands.prepare(target["name"])

    jobs = [(name, path, receptor_path, box) for name, path in library]
    log.info("docking %d compounds", len(jobs))

    with ProcessPoolExecutor() as pool:
        results = list(pool.map(dock_one, jobs))

    ranked = rank(results)
    log.info("best hit %s at %.2f kcal/mol", ranked[0]["ligand"], ranked[0]["affinity"])
    return ranked


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    for hit in run(config.load_target(sys.argv[1])):
        print(f"{hit['rank']:>3}  {hit['ligand']:<16} {hit['affinity']:>7.2f}")
