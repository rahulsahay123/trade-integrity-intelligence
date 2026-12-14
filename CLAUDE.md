# Working rules for this repository

- Use only the neutral names in docs/NAMING.md. Never write client, programme, tender or
  internal system names in any file, data value, PDF, commit message or UI text.
- Run `python scripts/check_sensitive.py` before every commit; do not commit if it fails.
- The project owner is new to this stack: work in small steps, explain plainly, and wait
  for explicit approval before each step and before every push.
- Secrets live only in Streamlit Cloud secrets or a local, git-ignored `.streamlit/secrets.toml`.
- Keep API spend low: default model claude-haiku-5-5, answer caching, prompt caching,
  and the per-session question cap.
- All synthetic or simulated data must be labelled as such (record_origin column, PDF footer).
