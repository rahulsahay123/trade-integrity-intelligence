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
- `documents/` synthetic PDFs and the document register (Step 5)

`record_origin = synthetic` or `simulated (CIP)`. The answer key is in `docs/SCENARIOS.md`.
