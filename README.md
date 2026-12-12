# GEN-DOCK

Genomic Triggered Automated Docking.

A genomic finding arrives from a hospital system as an MQTT message. If the
variant is one we have a protein target for, the pipeline downloads the
structure, docks a small ligand library against it, ranks the results and
writes them into an EMR as HL7 FHIR R4 Observations.

```
HIS simulator --MQTT--> trigger --> receptor prep --> docking --> ranking --> FHIR mapper --REST--> EMR
                                         |
                                     RCSB PDB
```

## Running it

Everything runs in Docker. You need Docker and about 4 GB of free disk.

Copy the environment file first. Compose will not start without it:

```bash
cp .env.example .env
```

```bash
docker compose up -d mosquitto emr      # broker and FHIR server
docker compose up --build gendock       # the pipeline, waits for events
docker compose run --rm his             # send one test event
```

Watch the pipeline log. After a minute or two you should see docking scores,
then an Observation being posted. Check it landed:

```bash
curl "http://localhost:8080/fhir/Observation?subject=Patient/demo-001&_pretty=true"
```

The EMR is a HAPI FHIR server, an open source reference implementation of
FHIR R4. It stands in for the hospital EMR, which we do not have access to.
Only the base URL in `.env` would change.

## Running one piece on its own

```bash
pip install -r requirements.txt
python -m services.pipeline.receptor braf_v600e   # prepare one target
python -m services.pipeline.docking braf_v600e    # dock the library
python -m services.fhir_mapper.mapper braf_v600e  # map and upload results
```

`requirements.txt` includes rdkit and vina, which the receptor and docking
steps need. vina has no pip wheel on most platforms, so that install fails
on a plain Windows machine. To run the tests, or only the FHIR mapper, use
`requirements-test.txt` instead.

```bash
pip install -r requirements-test.txt
pytest                                  # the tests needing a server skip
docker compose up -d emr && pytest      # all of them, for real
```

## Layout

| Path | What it does |
| --- | --- |
| `services/his_simulator/` | Publishes fake patient events |
| `services/trigger/` | Listens, validates, decides whether to run |
| `services/pipeline/` | Receptor prep, ligand prep, docking, ranking |
| `services/fhir_mapper/` | Builds FHIR Observations and posts them |
| `targets/` | One YAML per target, this is the configuration |
| `ligands/` | One SMILES file per target |
| `tests/` | pytest |

## Adding a target

Drop a YAML in `targets/`. Nothing else changes.

```yaml
gene: KRAS
variant: p.Gly12Cys
pdb_id: 6OIM
ligand_code: MOV      # residue name of the co-crystallised ligand
chain: A
```

## Limitations

See `docs/limitations.md`. Short version: research demonstrator, synthetic
patients, no clinical meaning.
