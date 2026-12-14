# Data: what came from the client and what we generated

| Folder | Origin | Contents |
|---|---|---|
| [`client_extract/raw/`](client_extract/raw/) | **Client** | The three anonymized extracts as received, with neutral file names and wording only |
| [`client_extract/cleansed/`](client_extract/cleansed/) | **Client, cleansed** | The same records after the quality rules in `docs/DATA_QUALITY.md`; every row keeps its source file and Excel row |
| [`synthetic/structured/`](synthetic/structured/) | **Generated** | Survey data, extra years of events, routes, persons, reference names, and the simulated case platform |
| [`synthetic/documents/`](synthetic/documents/) | **Generated** | 7 synthetic PDFs (seizure, forensic, transport, case, test purchase, survey) and the document register linking each to its records |

Every table also carries a `record_origin` column: `client extract`, `synthetic` or `simulated (CIP)`.
The app shows this label on every answer.
