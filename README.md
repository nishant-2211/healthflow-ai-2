<div align="center">

# HealthFlow AI

### Healthcare Data Pipeline · De-identification · Star Schema · AI Insights

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.57-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io)
[![Databricks](https://img.shields.io/badge/Databricks_Free_Edition-FF3621?style=for-the-badge&logo=databricks&logoColor=white)](https://databricks.com)
[![Claude AI](https://img.shields.io/badge/Claude_Sonnet_4.6-D97706?style=for-the-badge&logo=anthropic&logoColor=white)](https://anthropic.com)
[![Delta Lake](https://img.shields.io/badge/Delta_Lake-003366?style=for-the-badge&logo=apachespark&logoColor=white)](https://delta.io)

**v2 — Updated Edition**

End-to-end healthcare analytics pipeline on **Databricks Free Edition (Serverless)** — ingests 55,500 patient records, de-identifies all PHI with SHA-256 pseudonymisation, builds a star schema, detects billing anomalies with deterministic IQR fencing, and surfaces Claude-generated insights through an interactive Streamlit dashboard.

</div>

---

## What Changed in v2 — From LLM-Everywhere to Deterministic-First

> **v1 used the LLM for everything** — including anomaly detection itself. Claude would receive raw aggregated data and decide what counts as an outlier. That approach is non-reproducible: different runs or model versions can flag different records, there is no audit trail, and the LLM has no guaranteed statistical grounding.

**v2 separates concerns cleanly:**

| Concern | v1 | v2 |
|---|---|---|
| Anomaly detection | LLM decides what is anomalous | Tukey IQR fencing — pure math, fully reproducible |
| Patient risk flags | LLM judgement | Rule-based: urgent admissions + above-average LOS + repeat admissions |
| Star schema | Not present | Full `fact_admissions` + 5 dimension tables |
| De-identification | Basic | SHA-256 pseudonymisation + isolated identity map + downstream leak checks |
| LLM role | Detection + explanation | Explanation and summarisation only — LLM never touches raw data or detects anything |
| Pipeline notebooks | 4 notebooks (ingest → transform → aggregate → LLM) | 6 notebooks with dedicated stages: bronze → silver (de-id) → gold (star schema) → views → anomaly detection → AI insights |
| Fallback | None | Deterministic fallback report if Claude API is unavailable |
| NL query | LLM writes SQL | LLM returns a view name only; pre-written trusted SQL runs against an allow-list |

The LLM is still valuable — it explains pre-flagged findings in natural language, routes plain-English questions to the right view, and summarises query results. But it never detects, never constructs SQL, and never sees patient-level data.

---

## Architecture

```
healthcare_dataset.csv  (55,500 rows)
         │
         │  Databricks Volume
         ▼
NB01 ──► bronze.patients_raw               (55,500 rows · Delta)
         │
         ▼  SHA-256 de-identification
NB02 ──► silver.patients_deidentified      (54,966 rows · no names)
     ──► silver.patient_identity_map       (compliance-only · isolated)
         │
         ▼  Star schema
NB03 ──► gold.dim_patient / dim_hospital / dim_condition
     ──► gold.dim_insurance / dim_date / fact_admissions
         │
         ▼  SQL views
NB04 ──► gold.vw_billing_by_condition
     ──► gold.vw_hospital_performance
     ──► gold.vw_demographics
     ──► gold.vw_length_of_stay
         │
         ▼  Deterministic detection (no LLM)
NB05 ──► gold.billing_anomalies  (106 rows)
     ──► gold.vw_billing_anomalies
     ──► gold.patient_risk_flags (34,407 rows)
         │
         ▼  Claude API (fallback: deterministic report)
NB06 ──► gold.ai_insights
         │
         ▼
app.py  ──  Streamlit dashboard
        ├── reads all gold views via SQL Warehouse
        ├── generate_app_insights()  ── live Claude API call
        ├── route_nl_query()         ── LLM picks view name only
        └── summarize_result()       ── LLM explains query result
```

---

## What Was Built

- **Medallion Architecture** — Bronze → Silver → Gold with Delta Lake on Databricks Free Edition Serverless (no clusters, no external storage)
- **SHA-256 de-identification** — Patient and doctor names hashed to `patient_id` / `doctor_id`; real names isolated in `silver.patient_identity_map` and dropped from all downstream tables
- **Star schema** — `fact_admissions` (54,966 rows) joined to 5 dimension tables; all FKs are deterministic SHA-256 hashes so the model is fully reproducible
- **4 semantic SQL views** — Pre-aggregated, de-identified views for billing, hospitals, demographics, and length-of-stay
- **IQR billing anomaly detection** — Tukey fencing computed per medical condition; stores Q1, Q3, and fence values for auditability; zero LLM involvement
- **Patient risk flags** — Rule-based: urgent/emergency admissions with above-average LOS, plus repeat admissions
- **Live Claude AI report** — `generate_app_insights()` in the Streamlit app calls the Claude API with aggregated gold-view data and renders a structured markdown report (Claude explains pre-flagged results; it does not detect anything)
- **NL query layer** — User asks a plain-English question; the LLM returns a view name only (never SQL); pre-written trusted SQL runs against the allow-listed view; result is summarised by Claude
- **Output validation** — Generated text is checked against the real-name identity map before display; PHI column names are checked on every query result
- **Graceful fallbacks** — Claude API blocked inside Databricks Free Edition → NB06 writes a deterministic report; app-level API failure → deterministic fallback shown in Tab 4

---

## Tech Stack

| Component | Technology |
|---|---|
| Compute | Databricks Free Edition · Serverless only |
| Spark | 4.1.0 (managed serverless runtime) |
| Storage format | Delta Lake |
| Catalog | Unity Catalog — `healthflow_catalog` |
| Data access | Databricks SQL Warehouse via `databricks-sdk` |
| AI / LLM | Anthropic Claude claude-sonnet-4-6 |
| Dashboard | Streamlit 1.57 |
| Language | Python 3.12 |

---

## Medallion Layers

### Bronze — Raw Ingestion (`bronze.patients_raw`)

Exact copy of the source CSV landed in Delta with lineage metadata added.  
**55,500 rows.** All 15 source columns renamed to snake_case. No transformations.

### Silver — De-identified (`silver.patients_deidentified`)

Types cast, dates parsed, `length_of_stay` derived, duplicates removed.  
**54,966 rows** (534 dropped as duplicates or null-cast failures).

PHI removed:
- `name` → `patient_id` (SHA-256 of `lower(trim(name))`)
- `doctor` → `doctor_id` (SHA-256 of `lower(trim(doctor))`)
- Both original columns dropped

`silver.patient_identity_map` — the **only** table with real names. Isolated; no FK to any analytics table.

### Gold — Star Schema + Views

`fact_admissions` (54,966 rows) + 5 dimension tables built from Silver only.

| Table / View | Purpose |
|---|---|
| `gold.fact_admissions` | One row per admission; all FKs are SHA-256 hashes |
| `gold.dim_patient` | patient_id, age, gender, blood_type, age_group |
| `gold.dim_hospital` | hospital_id (hash), hospital_name |
| `gold.dim_condition` | 6 medical conditions |
| `gold.dim_insurance` | Insurance providers |
| `gold.dim_date` | Date dimension (year, month, quarter, day_of_week) |
| `gold.vw_billing_by_condition` | Avg/min/max billing per condition |
| `gold.vw_hospital_performance` | Patients, avg billing, urgent rate per hospital |
| `gold.vw_demographics` | Counts and billing by age_group × gender |
| `gold.vw_length_of_stay` | Avg and max stay by condition × admission_type |
| `gold.billing_anomalies` | 106 IQR-flagged billing records with fence values |
| `gold.vw_billing_anomalies` | View over billing_anomalies (used by app + NB06) |
| `gold.patient_risk_flags` | 34,407 risk-flagged admissions |
| `gold.ai_insights` | Latest AI/deterministic report (written by NB06) |

---

## Project Structure

```
healthflow-ai/
├── app.py                               # Streamlit dashboard (main entry point)
├── .env                                 # Credentials — not committed
├── TECHNICAL_WRITEUP.md                 # Deep-dive design decisions
├── requirements.txt
│
└── databricks/                          # PySpark notebooks — run in order
    ├── 01_bronze_ingestion.ipynb        # Volume CSV → bronze.patients_raw
    ├── 02_silver_deidentification.ipynb # De-identify → silver layer
    ├── 03_gold_star_schema.ipynb        # Star schema → gold layer
    ├── 04_semantic_views.ipynb          # SQL views over star schema
    ├── 05_anomaly_detection.ipynb       # IQR fencing + risk flags (no LLM)
    └── 06_ai_insights.ipynb             # Claude report (fallback if API blocked)
```

---

## Getting Started

### Prerequisites

- Python 3.12+
- Databricks Free Edition workspace
- CSV uploaded to a Databricks Volume at:  
  `/Volumes/healthflow_catalog/healthflow_schema/healthflow_volume/healthcare_dataset.csv`
- Anthropic API key (for the Streamlit app; optional for notebooks)

### Environment Variables

Create `.env` in the project root:

```env
# Databricks
DATABRICKS_HOST=https://<your-workspace>.cloud.databricks.com
DATABRICKS_TOKEN=<your-personal-access-token>
DATABRICKS_WAREHOUSE_ID=<your-sql-warehouse-id>

# Anthropic (used by app.py — not needed for notebooks)
ANTHROPIC_API_KEY=sk-ant-...
```

No cluster ID, no Azure credentials, no ADLS connection strings.

### Run the Pipeline

Upload the 6 notebooks to your Databricks workspace and run them in order:

```
01_bronze_ingestion
    → 02_silver_deidentification   ← security gate: fails if name/doctor columns leak
        → 03_gold_star_schema
            → 04_semantic_views
                → 05_anomaly_detection   ← IQR fencing, no LLM
                    → 06_ai_insights     ← Claude explains; falls back to deterministic if API blocked
```

Each notebook has a verification cell at the end that raises an `AssertionError` if its
output is missing or incorrect, preventing downstream notebooks from running on bad data.

### Run the Dashboard

```bash
streamlit run app.py
```

Open `http://localhost:8501`. The app connects to your Databricks SQL Warehouse via the
SDK and calls the Anthropic API directly from your machine.

---

## Security & De-identification

All PHI (patient names, doctor names) is SHA-256 hashed in NB02 and never appears in any
Gold table, view, AI prompt, or query result.

| Check | Where it happens |
|---|---|
| `name` and `doctor` absent from Silver | NB02 final assertion cell |
| All downstream reads from Silver only (never Bronze) | NB03–NB06 source tables |
| Claude only sees aggregate summaries | `generate_app_insights()`, `summarize_result()` |
| Query results checked for PHI column names | `_validate_output()` in app.py |
| Generated text checked against real name list | `_validate_summary()` + `load_identity_names()` |
| LLM never constructs SQL | `route_nl_query()` returns view name only |

---

## AI Layer — What Claude Does and Does Not Do

Claude's role is strictly to **explain** pre-flagged findings — it never detects anomalies.

**AI Insights tab** (`generate_app_insights`):
- Reads 4 aggregated gold views (no row-level data, no patient IDs)
- Builds a structured prompt with counts, averages, and fence values
- Calls `claude-sonnet-4-6` with `max_tokens=2000`
- Validates output against real names before display
- Falls back to a deterministic report if the API is unavailable

**NL Query layer** (`route_nl_query` → `summarize_result`):
- Routing call: `max_tokens=20` — LLM returns a view name or "NO_MATCH"
- View name checked against a hardcoded allow-list before any SQL runs
- Summary call: `max_tokens=200` — LLM explains the retrieved aggregate data
- Both outputs validated before display

**What the LLM never does:**
- Decides whether a billing amount is anomalous
- Writes or modifies SQL
- Sees patient names, doctor names, or row-level admission records
- Accesses tables directly — it only sees data the app explicitly passes it

---

## Dataset

| Metric | Value |
|---|---|
| Source records | 55,500 |
| After clean / dedup | 54,966 |
| Medical conditions | 6 (Arthritis, Diabetes, Hypertension, Obesity, Cancer, Asthma) |
| Billing anomalies detected | 106 (all negative billing amounts — synthetic data artifact) |
| Patient risk flags | 34,407 (62.6% — reflects synthetic LOS uniformity) |
| Average billing amount | $25,544 |
| Average length of stay | 15.5 days |
| Urgent admission rate | 33.5% |

> **Note:** This is a synthetic dataset. The anomaly and risk rates reflect the data generation
> process, not real clinical patterns. See `TECHNICAL_WRITEUP.md` for a full explanation.

---

## Known Limitations

- **Synthetic data** — numbers are illustrative, not clinically meaningful
- **Claude API blocked in Databricks Free Edition** — NB06 always writes a deterministic fallback; the live Claude report is generated in app.py instead
- **Exact dates retained** — HIPAA Safe Harbor requires dates to be year-only; this prototype keeps full dates
- **Identity map RBAC** — column-level access control on `silver.patient_identity_map` is recommended but requires a paid Unity Catalog entitlement to enforce
- **Full overwrite only** — no incremental loading; every notebook is idempotent but reruns the full dataset

---

## Author

**Nishant**

[![LinkedIn](https://img.shields.io/badge/LinkedIn-nishant2211-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://linkedin.com/in/nishant2211)
[![GitHub](https://img.shields.io/badge/GitHub-nishant--2211-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/nishant-2211)

---

<div align="center">

Built with Databricks · Delta Lake · Claude AI · Streamlit

</div>
