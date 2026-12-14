# Trade Integrity Intelligence

A conversational analytics prototype for brand-protection data: market pack surveys,
enforcement and forensic records, and case intelligence. Analysts ask questions in plain
language and every answer is traced back to its source records.

> Status: Step 6 of 10 (data ready; app in progress). Prototype only. Data is anonymized sample data plus
> clearly labelled synthetic data.

## Stack

Python · Streamlit (Community Cloud) · Claude API · DuckDB · Neo4j AuraDB · GitHub

## Repository layout

| Folder | Purpose |
|---|---|
| `app/` | Streamlit app (`streamlit_app.py` is the entry point) |
| `src/tii/` | Data pipeline, semantic layer, knowledge graph, assistant |
| `data/client_extract/` | **Data shared by the client** (`raw/` as received, `cleansed/` after quality rules) |
| `data/synthetic/` | **Data we generated** to fill gaps (`structured/` tables, `documents/` PDFs) |
| `docs/` | Naming conventions, data-quality report, demo script |
| `scripts/` | Utilities, including the sensitive-name check |
| `tests/` | Automated checks |

## Safety rails

- `scripts/check_sensitive.py` blocks confidential names. It stores only fingerprints of the
  blocked terms, never the terms. It runs on every push via GitHub Actions.
- Secrets are never committed: see `.streamlit/secrets.toml.example`.

## Run locally (optional)

```bash
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

## Deployment note

After pushing a code change, open the app's menu on the hosting dashboard and choose **Reboot app**.
The automatic update reloads only the files in `app/`; a reboot also reloads the analysis engine in `src/`.
Settings (access code, question limits, model) live in the app's Secrets and can be changed without a code change.
