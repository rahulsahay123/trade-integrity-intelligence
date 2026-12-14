# Naming conventions

All names in this repository are neutral. No client, programme, tender or internal
system names appear anywhere: code, data, documents, commit messages or the UI.

| Concept | Name used here | Short form |
|---|---|---|
| The organization the analysis is for | the client / brand owner | — |
| Market survey of collected empty packs | Market Pack Survey | MPS |
| Enforcement, seizure and forensic records | Enforcement and Forensic Records | EFR |
| Case development and entities of interest (simulated) | Case Intelligence Platform | CIP |
| Team using the solution | Brand Protection team | — |
| Access control | role-based access | — |
| Samples belonging to the brand owner | Owner Authentic / Owner Counterfeit | — |
| Group of counterfeits from a common source | Counterfeit Group | CF Group |

If a new confidential term turns up, add it to the check with
`python scripts/add_blocked_term.py` (the term itself is never written to the repository).
