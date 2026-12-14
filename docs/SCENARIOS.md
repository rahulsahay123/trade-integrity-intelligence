# Planted scenarios (answer key)

The synthetic data contains known patterns so the assistant's answers can be checked.
Codes come from the client extract; names in brackets are fictional display names.
All checks below are automated in `tests/test_synthetic.py`.

| # | Business question | Scenario | What the data shows |
|---|---|---|---|
| 1 | Where are indicators changing materially, and what drives it? | Counterfeit Brand_008 (Regent Blue) rising in Country_051 (Kestland) | Survey counterfeit share of Brand_008 rises from about 4% (2028) to about 35% (2032). Country_018 (Marovia) is second. |
| 2a | Do survey and enforcement data correspond? | Country_051 | Seizures of counterfeit Brand_008 rise in step with the survey: about 1 a quarter in 2028, 6 or more in 2032. |
| 2b | ...or diverge? | Country_009 (Veloria) as a transit hub | Many sea seizures of Brand_010 (Calden) every quarter, while the survey shows a low counterfeit share in the market. |
| 2c | ...or diverge the other way? | Country_018 blind spot | Survey shows counterfeit and illicit-white share rising; only one enforcement event a year. |
| 2d | ...or is there insufficient evidence? | Country_054 (Lindor) in 2028 | Only 30 packs per survey wave and no enforcement events. |
| 3 | Which entities recur, and what evidence supports proposed relationships? | Organization_023 (Nordline Logistics Ltd) | Carrier on most shipments into Country_051 and Country_009. The case platform holds "Nordline Logistics Limited" and "K. Venn", which match a carrier and a driver (Kaspar Venn) in the enforcement data. Tallow Bay Traders appears only in documents and the case platform. |
| 4 | Which routes or patterns indicate an emerging threat? | New route Location_004 (Q-Terminal, Country_003) > Location_007 (Port Ansel) > Location_002 (Kesh Harbor) | 16 shipments, first seen August 2031, none before. CF Group Group_001 (origin Country_003, a client fact) links the seizures. |
| 5 | For a case: what is available, what needs review, what is missing? | CASE-01 / Group_001 | Proposed matches pending review; relationship CIP-R-003 (Tallow Bay Traders supplies Selmar Distribution) has no evidence. |
