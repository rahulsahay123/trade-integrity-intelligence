# Generated data (not client data)

Created to fill gaps in the client extract, anchored on codes that exist in it.

- `structured/` produced by `scripts/run_synthesize.py` (fixed seed, reproducible):
  - `mps_pack.csv` Market Pack Survey packs
  - `syn_event.csv`, `syn_sample.csv` extra years of enforcement events and samples
  - `syn_shipment.csv`, `syn_routing_leg.csv`, `syn_party.csv` shipments with ordered routes and parties
  - `syn_person.csv`, `syn_event_person.csv` fictional persons linked to events
  - `cip_entity.csv`, `cip_relationship.csv`, `cip_case.csv` simulated Case Intelligence Platform
  - `ref_*.csv` fictional display names for codes, for readability only
  - `scenario_anchors.json` the records the documents in Step 5 will refer to
- `documents/` produced by `scripts/run_documents.py`: 7 synthetic PDFs (2-3 pages each) and
  `document_register.csv`, which links each PDF to its records (event, shipment, samples, CF Group,
  case, survey wave) and stores a SHA-256 checksum. The same links are in each PDF's metadata.

  | Document | Type |
  |---|---|
  | DOC-SR-00213 | Seizure report, Kesh Harbor (new route) |
  | DOC-SR-00182 | Seizure report, Port Ansel (transit hub) |
  | DOC-FR-G001 | Forensic examination report, Group_001 |
  | DOC-TD-0016 | Bill of lading and road consignment note |
  | DOC-CN-CASE01 | Case note, simulated case platform |
  | DOC-TP-00187 | Test purchase report, Country_018 |
  | DOC-MS-051-2032-W2 | Market Pack Survey wave summary |

`record_origin = synthetic` or `simulated (CIP)`. The answer key is in `docs/SCENARIOS.md`.
