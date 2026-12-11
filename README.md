# U.S. Border Truck Gateways

**Freight operations case study · Python, SQLite, BTS data · 2019–2025**

Where was inbound truck traffic concentrated, and which gateways drove the 2025 change? For a carrier or importer, this is a starting point for asking where a disruption would create the most exposure—not an estimate of spare capacity or a recommendation to reroute.

![Two charts compare truck crossings and the top-three gateway share for Canada and Mexico](reports/concentration.svg)

## Findings

| 2025 metric | Canada → U.S. | Mexico → U.S. |
| --- | ---: | ---: |
| Reported truck crossings | 5,267,459 | 7,589,315 |
| Change from 2024 | −283,171 (−5.1%) | −27,892 (−0.4%) |
| Share at three busiest gateways | 58.1% | 62.5% |
| Busiest gateway | Detroit (21.5%) | Laredo (38.8%) |

- **Laredo is the clearest single-gateway exposure.** It handled nearly two in five Mexico-to-U.S. truck crossings in 2025. The three busiest Mexico-border gateways still handled more than 60% whether El Paso and Ysleta were combined (62.5%) or left as separate reporting codes (61.3%).
- **Detroit drove the largest Canadian-border decline.** Detroit recorded 265,758 fewer crossings; Port Huron recorded 144,554 more. These are contributions to the border total, not evidence that the same trucks switched ports.
- **Mexico’s near-flat total concealed larger local moves.** Eagle Pass gained 112,760 crossings while Laredo and Otay Mesa lost 81,244 and 69,648, respectively. A border total alone would miss those changes.

**Operational next step:** Check your own shipment share through Laredo, Detroit and Port Huron, then measure wait time, inspection constraints and alternative capacity before revising a routing plan.

## Method and limits

The source counts inbound crossing events reported by CBP, not unique trucks, tonnage, cargo value, outbound traffic or wait time.[1][4] The locked extract contains 8,112 published port-month counts and covers all 168 border-months (two borders × 84 months). Individual ports need not report in every month: the workflow preserves one explicit zero, does not create missing monthly rows, and sums only recorded crossings. The change table treats a gateway absent in one endpoint year as contributing zero **reported** volume for that endpoint.

CBP separated the Ysleta port of entry from El Paso on March 1, 2020.[2] The pinned data first shows a separate Ysleta truck count in March 2020. The main report combines codes `2401` and `2402` in every year for a comparable gateway definition. It retains the original code-level results as a sensitivity check. Port codes do not necessarily correspond to individual bridges.[2]

SQL rolls monthly counts up to annual gateway totals, ranks by crossings within each border-year, and computes top-three share plus HHI (the sum of squared percentage shares on a 0–10,000 scale). Python checks all border-year totals against the input independently and reconciles each border’s signed 2024–2025 contributions to its net change.

**Release cross-check:** The separately published 2025 annual release supplies 19 benchmark numbers; 11 match the rolling snapshot exactly, including all six selected port-year comparisons.[3] The 2024 and 2025 national counts in the snapshot are 80 and 30 higher than the release; the largest difference in the check is 1,644 fewer at the national level in 2022. The [reconciliation](reports/release-reconciliation.csv) preserves all differences. The project uses the coherent downloadable snapshot throughout and does not assume a cause for the differences.

## Reproduce

Python 3.12+; standard library only. Clone the repository and run from its root:

```sh
python -m unittest discover -s tests -v
python build.py
```

The build is offline and checks the snapshot SHA-256 before writing outputs. `python build.py --output new-reports` writes a fresh copy elsewhere. `python build.py --verify-live` optionally compares the current BTS feed with the pinned scope and fails on revisions without updating any files. The input query, retrieval date and hash are in [`data/source-lock.json`](data/source-lock.json). BTS declares the source data public domain.[1]

| Output | Use |
| --- | --- |
| [`annual-kpis.csv`](reports/annual-kpis.csv) | Annual totals, active gateways, top-one/top-three shares and HHI at both geographies |
| [`gateway-change.csv`](reports/gateway-change.csv) | Full 2024–2025 contribution table, sorted by absolute change per border |
| [`release-reconciliation.csv`](reports/release-reconciliation.csv) | Comparison against selected annual release tables |
| [`audit.json`](reports/audit.json) | Coverage, source hash and reconciliation counts |
| [`gateways.sql`](sql/gateways.sql) | Aggregation, window functions and change calculations |

## Sources

[1] https://data.bts.gov/api/views/keg4-3bc2.json — BTS Border Crossing Entry Data — dataset metadata
[2] https://www.bts.gov/browse-statistical-products-and-data/statistical-products/border-crossingdata-entry-coverage — BTS coverage, definitions and reporting notes
[3] https://www.bts.gov/newsroom/border-crossing-data-annual-release-2025 — BTS 2025 annual release — benchmark tables
[4] https://www.bts.gov/explore-topics-and-geography/geography/border-crossingentry-data — BTS Border Crossing/Entry Data — program overview
