# Client extract

Data shared by the client: three anonymized Enforcement and Forensic Records extracts.

- `raw/` the extracts as received. Only file names and owner wording were neutralized, and file
  author metadata was removed, before they entered this repository. Values are otherwise unchanged.
- `cleansed/` produced by `scripts/run_cleanse.py`. See `docs/DATA_QUALITY.md` for every rule applied.
  `dq_issues.csv` lists each issue with its original value, source file and Excel row.

`record_origin = client extract`
