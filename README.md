# Trade Integrity Intelligence

A conversational analytics prototype for brand-protection data: market pack surveys,
enforcement and forensic records, and case intelligence. Analysts ask questions in plain
language and every answer is traced back to its source records.

> Status: setup (Step 2 of 10). Prototype only. Data is anonymized sample data plus
> clearly labelled synthetic data.

## Stack

Python · Streamlit (Community Cloud) · Claude API · DuckDB · Neo4j AuraDB · GitHub

## Repository layout

| Folder | Purpose |
|---|---|
| `app/` | Streamlit app (`streamlit_app.py` is the entry point) |
| `src/tii/` | Data pipeline, semantic layer, knowledge graph, assistant |
| `data/raw/` | Anonymized sample extracts (neutral names) |
| `data/processed/` | Cleansed and harmonized data |
| `data/documents/` | Synthetic PDF documents and the document register |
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
