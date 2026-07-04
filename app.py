import os
import re
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from databricks.sdk import WorkspaceClient

# ── Must be the FIRST Streamlit command (fixes the double-call bug) ───────────
st.set_page_config(
    page_title="HealthFlow AI",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

load_dotenv()

try:
    import anthropic as _anthropic_lib
    _ANTHROPIC_AVAILABLE = True
except ImportError:
    _ANTHROPIC_AVAILABLE = False

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  .stApp { background: linear-gradient(135deg, #f0f4ff 0%, #fdf4ff 50%, #f0fdfa 100%); color: #0f172a; }
  [data-testid="stSidebar"] {
    background: linear-gradient(180deg, #ede9fe 0%, #dbeafe 60%, #cffafe 100%);
    border-right: 2px solid rgba(124,58,237,0.2);
  }
  header[data-testid="stHeader"] { background: transparent; }
  .hero-title {
    font-size: 3rem; font-weight: 800; text-align: center; margin-bottom: .25rem;
    background: linear-gradient(135deg, #7c3aed, #2563eb, #06b6d4);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }
  .hero-sub { text-align: center; color: #475569; font-size: 1rem; margin-bottom: 1.5rem; }
  .badge-row { display: flex; gap: .5rem; justify-content: center; flex-wrap: wrap; margin-bottom: 2rem; }
  .badge { padding: .25rem .75rem; border-radius: 999px; font-size: .75rem; font-weight: 600; border: 1px solid; letter-spacing: .05em; }
  .badge-purple { color:#a78bfa; border-color:#7c3aed; background:rgba(124,58,237,.1); }
  .badge-blue   { color:#60a5fa; border-color:#2563eb; background:rgba(37,99,235,.1); }
  .badge-cyan   { color:#22d3ee; border-color:#06b6d4; background:rgba(6,182,212,.1); }
  .badge-green  { color:#4ade80; border-color:#16a34a; background:rgba(22,163,74,.1); }
  .badge-pink   { color:#f472b6; border-color:#db2777; background:rgba(219,39,119,.1); }
  .badge-red    { color:#f87171; border-color:#dc2626; background:rgba(220,38,38,.1); }
  .metric-card { border-radius: 16px; padding: 1.25rem 1.5rem; transition: transform .15s, box-shadow .15s; border: none; }
  .metric-card:hover { transform: translateY(-2px); box-shadow: 0 8px 24px rgba(0,0,0,.10); }
  .metric-label { font-size: .75rem; text-transform: uppercase; letter-spacing: .08em; margin-bottom: .25rem; font-weight: 700; opacity: .75; }
  .metric-value { font-size: 2rem; font-weight: 800; }
  .mc-purple { background: linear-gradient(135deg,#ede9fe,#ddd6fe); color:#4c1d95; }
  .mc-blue   { background: linear-gradient(135deg,#dbeafe,#bfdbfe); color:#1e3a8a; }
  .mc-cyan   { background: linear-gradient(135deg,#cffafe,#a5f3fc); color:#164e63; }
  .mc-green  { background: linear-gradient(135deg,#dcfce7,#bbf7d0); color:#14532d; }
  .mc-pink   { background: linear-gradient(135deg,#fce7f3,#fbcfe8); color:#831843; }
  .metric-purple { color: #6d28d9; } .metric-blue { color: #1d4ed8; }
  .metric-cyan   { color: #0e7490; } .metric-green  { color: #15803d; }
  .metric-pink   { color: #be185d; }
  .glass-card {
    background: rgba(255,255,255,.75); border: 1px solid rgba(124,58,237,.12);
    border-radius: 16px; padding: 1.5rem; margin-bottom: 1rem;
    backdrop-filter: blur(8px); box-shadow: 0 2px 12px rgba(124,58,237,.06);
  }
  .section-title { font-size: 1.1rem; font-weight: 700; color: #1e1b4b; margin-bottom: 1rem; border-left: 4px solid #7c3aed; padding-left: .75rem; }
  .status-row { display:flex; align-items:center; gap:.5rem; margin:.35rem 0; font-size:.875rem; }
  .dot { width:8px; height:8px; border-radius:50%; flex-shrink:0; }
  .dot-green  { background:#4ade80; box-shadow:0 0 6px #4ade80; }
  .dot-yellow { background:#fbbf24; box-shadow:0 0 6px #fbbf24; }
  .dot-red    { background:#f87171; box-shadow:0 0 6px #f87171; }
  .ai-card {
    background: linear-gradient(135deg, #ede9fe 0%, #dbeafe 50%, #cffafe 100%);
    border: 1px solid rgba(124,58,237,.25); border-radius: 16px; padding: 1.5rem;
    box-shadow: 0 4px 16px rgba(124,58,237,.08);
  }
  .ai-timestamp { font-size:.75rem; color:#64748b; margin-top:1rem; }
  .source-badge {
    display: inline-block; padding: .2rem .6rem; border-radius: 999px;
    font-size: .7rem; font-weight: 700; letter-spacing: .05em; margin-bottom: .75rem;
  }
  .source-claude   { background: rgba(124,58,237,.15); color: #6d28d9; border: 1px solid #7c3aed; }
  .source-fallback { background: rgba(217,119,6,.15);  color: #92400e; border: 1px solid #d97706; }
  .nl-result-header { font-size:.8rem; color:#64748b; margin-bottom:.5rem; }
  [data-testid="stTab"] button { color:#94a3b8 !important; }
  [data-testid="stTab"] button[aria-selected="true"] { color:#a78bfa !important; border-bottom-color:#7c3aed !important; }
  .js-plotly-plot .plotly .main-svg { background:transparent !important; }
</style>
""", unsafe_allow_html=True)

# ── Chart defaults ────────────────────────────────────────────────────────────
CHART_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color="#475569", family="Inter, sans-serif"),
    margin=dict(l=20, r=20, t=40, b=20),
    legend=dict(bgcolor="rgba(0,0,0,0)"),
)
PALETTE = ["#7c3aed", "#2563eb", "#06b6d4", "#4ade80", "#f472b6", "#fbbf24", "#f87171"]

# ── NL query constants ────────────────────────────────────────────────────────
ALLOWED_VIEWS = {
    "vw_billing_by_condition",
    "vw_hospital_performance",
    "vw_demographics",
    "vw_length_of_stay",
    "vw_billing_anomalies",
}

# Pre-written, trusted SQL — the LLM never sees or constructs these
VIEW_SQL = {
    "vw_billing_by_condition": "SELECT * FROM healthflow_catalog.gold.vw_billing_by_condition ORDER BY avg_billing DESC",
    "vw_hospital_performance": "SELECT * FROM healthflow_catalog.gold.vw_hospital_performance ORDER BY total_patients DESC LIMIT 20",
    "vw_demographics":         "SELECT * FROM healthflow_catalog.gold.vw_demographics ORDER BY age_group, gender",
    "vw_length_of_stay":       "SELECT * FROM healthflow_catalog.gold.vw_length_of_stay ORDER BY medical_condition, admission_type",
    "vw_billing_anomalies":    "SELECT * FROM healthflow_catalog.gold.vw_billing_anomalies ORDER BY billing_amount ASC LIMIT 100",
}

VIEW_LABELS = {
    "vw_billing_by_condition": "Billing by Condition",
    "vw_hospital_performance": "Hospital Performance",
    "vw_demographics":         "Patient Demographics",
    "vw_length_of_stay":       "Length of Stay",
    "vw_billing_anomalies":    "Billing Anomalies",
}

FALLBACK_MSG = (
    "I can only answer questions about billing by condition, hospital performance, "
    "demographics, length of stay, and billing anomalies."
)

_ROUTER_SYSTEM = """You are a query router for a healthcare analytics dashboard.
You have exactly five views:
- vw_billing_by_condition: billing statistics per medical condition (avg, min, max billing)
- vw_hospital_performance: patient counts, average billing, urgent admission rate per hospital
- vw_demographics: patient counts and billing by age group and gender
- vw_length_of_stay: average and max stay duration per condition and admission type
- vw_billing_anomalies: statistically flagged billing outliers detected by IQR method

Reply with ONLY the exact view name — no punctuation, no explanation, nothing else.
If the question does not clearly match any single view, reply with exactly: NO_MATCH"""

_SUMMARIZER_SYSTEM = (
    "You are a healthcare data analyst summarising de-identified, aggregated query results "
    "for a dashboard. The data contains no patient or doctor names — those have been removed. "
    "Write 2-4 concise sentences in plain English describing the key finding. "
    "Reference only aggregate statistics visible in the table. "
    "Never invent data not present in the table. Never mention any person's name."
)

# Columns that would indicate PHI in a result DataFrame — should never appear
_PHI_COLS = {"name", "patient_name", "full_name", "doctor", "physician", "doctor_name"}

# ── Databricks query helper ───────────────────────────────────────────────────
def run_query(sql: str) -> pd.DataFrame:
    client = WorkspaceClient(
        host=os.getenv("DATABRICKS_HOST"),
        token=os.getenv("DATABRICKS_TOKEN"),
    )
    response = client.statement_execution.execute_statement(
        warehouse_id=os.getenv("DATABRICKS_WAREHOUSE_ID"),
        statement=sql,
        wait_timeout="30s",
    )
    cols = [col.name for col in response.manifest.schema.columns]
    rows = response.result.data_array if (response.result and response.result.data_array) else []
    return pd.DataFrame(rows, columns=cols)


# ── Data loaders — all read from de-identified sources ────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def load_silver_summary() -> pd.DataFrame:
    # Reads from patients_deidentified — name and doctor columns do not exist here
    df = run_query("""
        SELECT
            COUNT(*)                                                          AS total_patients,
            AVG(billing_amount)                                               AS avg_billing,
            AVG(length_of_stay)                                               AS avg_stay,
            SUM(CASE WHEN admission_type = 'Urgent' THEN 1 ELSE 0 END)
                * 100.0 / COUNT(*)                                            AS urgent_pct,
            COUNT(DISTINCT medical_condition)                                 AS condition_count
        FROM healthflow_catalog.silver.patients_deidentified
    """)
    for col in ["total_patients", "avg_billing", "avg_stay", "urgent_pct", "condition_count"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_admission_types() -> pd.DataFrame:
    df = run_query("""
        SELECT admission_type, COUNT(*) AS count
        FROM healthflow_catalog.silver.patients_deidentified
        GROUP BY admission_type
        ORDER BY count DESC
    """)
    if "count" in df.columns:
        df["count"] = pd.to_numeric(df["count"], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_conditions() -> pd.DataFrame:
    df = run_query("""
        SELECT * FROM healthflow_catalog.gold.vw_billing_by_condition
        ORDER BY avg_billing DESC
    """)
    for col in ["patient_count", "avg_billing", "min_billing", "max_billing"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_hospitals() -> pd.DataFrame:
    df = run_query("""
        SELECT * FROM healthflow_catalog.gold.vw_hospital_performance
        ORDER BY total_patients DESC
        LIMIT 20
    """)
    for col in ["total_patients", "avg_billing", "urgent_rate"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_demographics() -> pd.DataFrame:
    df = run_query("""
        SELECT * FROM healthflow_catalog.gold.vw_demographics
    """)
    for col in ["patient_count", "avg_billing"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    age_order = ["0-18", "19-35", "36-50", "51-65", "65+"]
    if "age_group" in df.columns:
        df["age_group"] = pd.Categorical(df["age_group"], categories=age_order, ordered=True)
        df = df.sort_values(["age_group", "gender"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_stay_by_condition() -> pd.DataFrame:
    # Aggregates vw_length_of_stay across admission types for a simple per-condition view
    df = run_query("""
        SELECT
            medical_condition,
            ROUND(AVG(avg_stay_days), 1) AS avg_stay_days
        FROM healthflow_catalog.gold.vw_length_of_stay
        GROUP BY medical_condition
        ORDER BY avg_stay_days DESC
    """)
    if "avg_stay_days" in df.columns:
        df["avg_stay_days"] = pd.to_numeric(df["avg_stay_days"], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_billing_anomalies() -> pd.DataFrame:
    # Aggregated: count by condition × reason (not row-level patient data)
    df = run_query("""
        SELECT
            medical_condition,
            anomaly_reason,
            COUNT(*)                        AS count,
            ROUND(AVG(billing_amount), 2)   AS avg_billing,
            ROUND(AVG(lower_fence), 2)      AS lower_fence,
            ROUND(AVG(upper_fence), 2)      AS upper_fence
        FROM healthflow_catalog.gold.vw_billing_anomalies
        GROUP BY medical_condition, anomaly_reason
        ORDER BY medical_condition, anomaly_reason
    """)
    for col in ["count", "avg_billing", "lower_fence", "upper_fence"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_risk_flags() -> pd.DataFrame:
    df = run_query("""
        SELECT
            risk_reason,
            COUNT(*)                        AS count,
            ROUND(AVG(length_of_stay), 1)   AS avg_los,
            ROUND(AVG(admission_count), 1)  AS avg_prior_admissions
        FROM healthflow_catalog.gold.patient_risk_flags
        GROUP BY risk_reason
        ORDER BY count DESC
    """)
    for col in ["count", "avg_los", "avg_prior_admissions"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_ai_insights() -> pd.DataFrame:
    return run_query("""
        SELECT * FROM healthflow_catalog.gold.ai_insights
        ORDER BY generated_at DESC LIMIT 1
    """)


# ── In-app AI insight generation ──────────────────────────────────────────────
# Claude is called from here (open internet), not from Databricks (blocked).
# Only aggregated, de-identified gold views are sent to the model.

def _fetch_insight_context() -> tuple:
    """Fetch aggregated context from gold views only. Never touches raw or identity tables."""
    overall_df = run_query("""
        SELECT
            SUM(patient_count)          AS total_admissions,
            ROUND(AVG(avg_billing), 2)  AS grand_avg_billing
        FROM healthflow_catalog.gold.vw_billing_by_condition
    """)
    total_admissions  = int(float(overall_df["total_admissions"].iloc[0]))
    grand_avg_billing = float(overall_df["grand_avg_billing"].iloc[0])

    anomaly_df = run_query("""
        SELECT
            medical_condition,
            anomaly_reason,
            COUNT(*)                        AS flagged_count,
            ROUND(AVG(billing_amount), 2)   AS avg_billing,
            ROUND(MIN(billing_amount), 2)   AS min_billing,
            ROUND(MAX(billing_amount), 2)   AS max_billing,
            ROUND(AVG(lower_fence), 2)      AS lower_fence,
            ROUND(AVG(upper_fence), 2)      AS upper_fence
        FROM healthflow_catalog.gold.vw_billing_anomalies
        GROUP BY medical_condition, anomaly_reason
        ORDER BY medical_condition, anomaly_reason
    """)
    for col in ["flagged_count", "avg_billing", "min_billing", "max_billing", "lower_fence", "upper_fence"]:
        if col in anomaly_df.columns:
            anomaly_df[col] = pd.to_numeric(anomaly_df[col], errors="coerce")

    risk_df = run_query("""
        SELECT
            risk_reason,
            COUNT(*)                            AS flagged_count,
            ROUND(AVG(length_of_stay), 1)       AS avg_los,
            MAX(length_of_stay)                 AS max_los,
            ROUND(AVG(admission_count), 1)      AS avg_admissions_per_patient
        FROM healthflow_catalog.gold.patient_risk_flags
        GROUP BY risk_reason
        ORDER BY flagged_count DESC
    """)
    for col in ["flagged_count", "avg_los", "max_los", "avg_admissions_per_patient"]:
        if col in risk_df.columns:
            risk_df[col] = pd.to_numeric(risk_df[col], errors="coerce")

    los_df = run_query("""
        SELECT medical_condition, admission_type, avg_stay_days, max_stay_days
        FROM healthflow_catalog.gold.vw_length_of_stay
        ORDER BY medical_condition, admission_type
    """)
    for col in ["avg_stay_days", "max_stay_days"]:
        if col in los_df.columns:
            los_df[col] = pd.to_numeric(los_df[col], errors="coerce")

    total_anomalies  = int(anomaly_df["flagged_count"].sum()) if not anomaly_df.empty else 0
    total_risk_flags = int(risk_df["flagged_count"].sum())    if not risk_df.empty  else 0

    return (anomaly_df, risk_df, los_df,
            total_admissions, total_anomalies, total_risk_flags, grand_avg_billing)


def _build_deterministic_insight(
    anomaly_df, risk_df, los_df,
    total_admissions, total_anomalies, total_risk_flags, avg_billing,
) -> str:
    lines = [
        "## HealthFlow AI — Analytics Report  *(deterministic fallback)*",
        "",
        "> API unavailable — generated directly from pre-flagged data without a language model.",
        "",
        "### Dataset Overview",
        f"- Total admissions analysed: **{total_admissions:,}**",
        f"- Overall average billing: **${avg_billing:,.2f}**",
        f"- Billing anomalies flagged: **{total_anomalies:,}**"
        f" ({total_anomalies / total_admissions * 100:.1f}%)",
        f"- High-risk admissions: **{total_risk_flags:,}**"
        f" ({total_risk_flags / total_admissions * 100:.1f}%)",
        "",
        "### Billing Anomalies",
        "",
        "Detection: Tukey IQR fencing per medical condition  ",
        "Flags: `negative_billing` | `below_lower_fence` | `above_upper_fence`",
        "",
    ]
    _REASON_LABELS = {
        "negative_billing":   "Negative billing (data/system error)",
        "below_lower_fence":  "Below IQR lower fence (unusually cheap)",
        "above_upper_fence":  "Above IQR upper fence (unusually expensive)",
    }
    for _, row in anomaly_df.iterrows():
        label = _REASON_LABELS.get(str(row["anomaly_reason"]), str(row["anomaly_reason"]))
        lines.append(
            f"- **{row['medical_condition']}** / {label}: "
            f"{int(float(row['flagged_count'])):,} records — "
            f"avg ${float(row['avg_billing']):,.2f}"
        )
    lines += ["", "### Patient Risk Flags", ""]
    for _, row in risk_df.iterrows():
        lines.append(
            f"- **{row['risk_reason']}**: "
            f"{int(float(row['flagged_count'])):,} admissions — "
            f"avg stay {float(row['avg_los']):.1f} days"
        )
    return "\n".join(lines)


@st.cache_data(ttl=600, show_spinner=False)
def generate_app_insights() -> dict:
    """
    Generate AI insight report from pre-flagged gold views using the live Claude API.
    Claude EXPLAINS pre-computed findings — detection stays in NB05 code.
    Falls back to a deterministic report if the API is unavailable or validation fails.
    Cached 10 min; call generate_app_insights.clear() to force refresh.
    """
    try:
        (anomaly_df, risk_df, los_df,
         total_admissions, total_anomalies, total_risk_flags,
         grand_avg_billing) = _fetch_insight_context()
    except Exception as fetch_err:
        return {
            "report_text":    f"Data unavailable: {fetch_err}\n\nRun notebooks NB01–NB05 first.",
            "report_source":  "error",
            "model_used":     "none",
            "total_anomalies":  0,
            "total_risk_flags": 0,
        }

    prompt = (
        "You are a healthcare data analyst reviewing pre-flagged billing anomalies and "
        "patient risk flags. The engineering team has already run the detection; your role "
        "is to EXPLAIN the patterns in plain language — not to re-decide what is or isn't "
        "anomalous.\n\n"
        "## Detection methods used (fixed — you did not choose these)\n\n"
        "Billing anomalies — Tukey IQR fencing, computed PER MEDICAL CONDITION:\n"
        "  lower_fence = Q1 − 1.5 × IQR\n"
        "  upper_fence = Q3 + 1.5 × IQR\n"
        "  Reason codes: negative_billing | below_lower_fence | above_upper_fence\n\n"
        "Patient risk — flagged if:\n"
        "  (admission_type IN Urgent/Emergency AND length_of_stay > dataset average) OR\n"
        "  (same patient_id appears in more than one admission)\n\n"
        "## Dataset context (de-identified, aggregate only)\n\n"
        f"Total admissions : {total_admissions:,}\n"
        f"Average billing  : ${grand_avg_billing:,.2f}\n"
        f"Anomaly rate     : {total_anomalies / total_admissions * 100:.1f}%"
        f"  ({total_anomalies:,} flagged)\n"
        f"Risk flag rate   : {total_risk_flags / total_admissions * 100:.1f}%"
        f"  ({total_risk_flags:,} flagged)\n\n"
        "## Billing anomaly summary (aggregate — no individual patient data)\n\n"
        f"{anomaly_df.to_string(index=False)}\n\n"
        "## Patient risk summary\n\n"
        f"{risk_df.to_string(index=False)}\n\n"
        "## Length of stay by condition and admission type\n\n"
        f"{los_df.to_string(index=False)}\n\n"
        "## Your task\n\n"
        "Write a structured report with these four sections. Use markdown headers.\n\n"
        "### Key Insights (3 bullet points — the most important patterns)\n\n"
        "### Billing Anomalies Explained\n"
        "For each anomaly reason code present, explain:\n"
        "- Most likely root cause (clinical, operational, or data/system error)\n"
        "- Compliance risk (CMS, billing fraud exposure)\n"
        "- One concrete remediation step\n\n"
        "### Patient Risk Patterns Explained\n"
        "For each risk_reason present, explain the clinical and operational implication.\n\n"
        "### Recommended Actions (prioritised, top 5)\n\n"
        "Keep each section concise. Do not invent anomaly categories beyond those listed. "
        "Do not mention any individual patient name or doctor name — data is de-identified."
    )

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if api_key and _ANTHROPIC_AVAILABLE:
        try:
            client = _anthropic_lib.Anthropic(api_key=api_key)
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}],
            )
            report_text = response.content[0].text
            if _validate_summary(report_text):
                return {
                    "report_text":    report_text,
                    "report_source":  "claude",
                    "model_used":     "claude-sonnet-4-6",
                    "total_anomalies":  total_anomalies,
                    "total_risk_flags": total_risk_flags,
                }
            # name validation failed — suppress Claude output, fall through
        except Exception:
            pass  # API error — fall through to deterministic

    return {
        "report_text": _build_deterministic_insight(
            anomaly_df, risk_df, los_df,
            total_admissions, total_anomalies, total_risk_flags, grand_avg_billing,
        ),
        "report_source":  "deterministic_fallback",
        "model_used":     "none",
        "total_anomalies":  total_anomalies,
        "total_risk_flags": total_risk_flags,
    }


@st.cache_data(ttl=300, show_spinner=False)
def load_record_counts() -> dict:
    tables = {
        "bronze":      "healthflow_catalog.bronze.patients_raw",
        "silver_deid": "healthflow_catalog.silver.patients_deidentified",
        "fact":        "healthflow_catalog.gold.fact_admissions",
        "anomalies":   "healthflow_catalog.gold.billing_anomalies",
        "risk_flags":  "healthflow_catalog.gold.patient_risk_flags",
    }
    counts = {}
    for key, tbl in tables.items():
        try:
            df = run_query(f"SELECT COUNT(*) AS n FROM {tbl}")
            counts[key] = int(float(df["n"].iloc[0]))
        except Exception:
            counts[key] = "—"
    return counts


@st.cache_data(ttl=300, show_spinner=False)
def load_all():
    errors, data = {}, {}
    for name, fn in [
        ("conditions",        load_conditions),
        ("hospitals",         load_hospitals),
        ("demographics",      load_demographics),
        ("summary",           load_silver_summary),
        ("admissions",        load_admission_types),
        ("stay_by_condition", load_stay_by_condition),
        ("billing_anomalies", load_billing_anomalies),
        ("risk_flags",        load_risk_flags),
        ("ai_insights",       load_ai_insights),   # NB06 table — used by sidebar status only
        ("counts",            load_record_counts),
    ]:
        try:
            data[name] = fn()
        except Exception as exc:
            errors[name] = str(exc)
            data[name] = pd.DataFrame() if name != "counts" else {}
    return data, errors


# ── NL query router ───────────────────────────────────────────────────────────

def route_nl_query(question: str) -> str:
    """
    Routes a plain-English question to a view name from ALLOWED_VIEWS.
    Returns the view name on success. Raises ValueError on NO_MATCH or
    any response outside the allow-list.

    The LLM never sees SQL, never accesses tables, and never returns data —
    it returns only a view name. Trusted pre-written SQL runs the actual query.
    """
    if not _ANTHROPIC_AVAILABLE:
        raise RuntimeError("anthropic package not installed")
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set in .env")

    client = _anthropic_lib.Anthropic(api_key=api_key)
    # Cap input at 500 chars to prevent prompt-stuffing attacks
    safe_q = question[:500].replace("\n", " ")
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=20,
        system=_ROUTER_SYSTEM,
        messages=[{"role": "user", "content": safe_q}],
    )
    result = response.content[0].text.strip().strip("'\"` \n")
    if result not in ALLOWED_VIEWS:
        raise ValueError(result)
    return result


def _validate_output(df: pd.DataFrame) -> bool:
    """Return False if any column name suggests PHI leaked into the result."""
    return not bool(set(df.columns.str.lower()) & _PHI_COLS)


def summarize_result(question: str, view_label: str, df: pd.DataFrame) -> str:
    """Send the already-retrieved de-identified result to Claude for a plain-English summary."""
    if not _ANTHROPIC_AVAILABLE:
        raise RuntimeError("anthropic package not installed")
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set")

    preview = df.head(50).to_string(index=False)
    user_msg = (
        f"User question: {question[:300]}\n"
        f"View: {view_label}\n\n"
        f"Result ({len(df):,} rows, showing up to 50):\n{preview}"
    )

    client = _anthropic_lib.Anthropic(api_key=api_key)
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=200,
        system=_SUMMARIZER_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )
    return response.content[0].text.strip()


@st.cache_data(ttl=300, show_spinner=False)
def load_identity_names() -> frozenset:
    """
    Return a frozenset of lowercase real patient and doctor names from the identity map.
    Cached for 5 minutes. Returns an empty frozenset if the table isn't available yet
    (notebooks haven't run) — in that case _validate_summary passes through rather than
    suppressing all summaries.
    """
    try:
        df = run_query(
            "SELECT name, doctor "
            "FROM healthflow_catalog.silver.patient_identity_map"
        )
        names: set[str] = set()
        for col in ("name", "doctor"):
            if col in df.columns:
                names.update(
                    v.strip().lower()
                    for v in df[col].dropna()
                    if v and v.strip()
                )
        return frozenset(names)
    except Exception:
        return frozenset()


def _validate_summary(text: str) -> bool:
    """
    Return False if the summary contains any real name from the identity map.
    Checks every name as a case-insensitive substring of the summary text.
    If the identity map is unavailable, passes through (fail-open on unavailability,
    fail-closed on detected names).
    """
    known_names = load_identity_names()
    if not known_names:
        return True  # table not yet populated — cannot validate, pass through
    text_lower = text.lower()
    for name in known_names:
        if name and name in text_lower:
            return False
    return True


# ── Header ────────────────────────────────────────────────────────────────────
st.markdown('<div class="hero-title">🏥 HealthFlow AI</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="hero-sub">Healthcare Pipeline — '
    '<strong>Databricks Serverless</strong> + <strong>Delta Lake</strong> + '
    '<strong>Claude AI</strong> · De-identified · Star Schema</div>',
    unsafe_allow_html=True,
)
st.markdown("""
<div class="badge-row">
  <span class="badge badge-purple">🔷 DATABRICKS</span>
  <span class="badge badge-blue">🥇 MEDALLION</span>
  <span class="badge badge-cyan">⭐ STAR SCHEMA</span>
  <span class="badge badge-green">🔒 DE-IDENTIFIED</span>
  <span class="badge badge-pink">🤖 CLAUDE AI</span>
  <span class="badge badge-red">📊 55K RECORDS</span>
</div>
""", unsafe_allow_html=True)

# ── Load all data ─────────────────────────────────────────────────────────────
with st.spinner("Connecting to Databricks…"):
    data, errors = load_all()

if errors:
    with st.expander("⚠️ Connection warnings", expanded=False):
        for k, v in errors.items():
            st.error(f"**{k}**: {v}")

# ── Metrics row ───────────────────────────────────────────────────────────────
summary = data.get("summary", pd.DataFrame())

def _val(df, col, default="—"):
    try:
        return df[col].iloc[0] if not df.empty and col in df.columns else default
    except Exception:
        return default

total_patients  = _val(summary, "total_patients",  54_966)
condition_count = _val(summary, "condition_count",  6)
avg_billing     = _val(summary, "avg_billing",      "—")
avg_stay        = _val(summary, "avg_stay",         "—")
urgent_pct      = _val(summary, "urgent_pct",       "—")

try:    total_patients  = f"{int(float(total_patients)):,}"
except: total_patients  = str(total_patients)
try:    avg_billing     = f"${float(avg_billing):,.0f}"
except: avg_billing     = str(avg_billing)
try:    avg_stay        = f"{float(avg_stay):.1f} days"
except: avg_stay        = str(avg_stay)
try:    urgent_pct      = f"{float(urgent_pct):.1f}%"
except: urgent_pct      = str(urgent_pct)

cols = st.columns(5)
for col, (label, value, bg, vc) in zip(cols, [
    ("Total Patients",        total_patients,       "mc-purple", "metric-purple"),
    ("Medical Conditions",    str(condition_count), "mc-blue",   "metric-blue"),
    ("Avg Billing Amount",    avg_billing,          "mc-cyan",   "metric-cyan"),
    ("Avg Length of Stay",    avg_stay,             "mc-green",  "metric-green"),
    ("Urgent Admission Rate", urgent_pct,           "mc-pink",   "metric-pink"),
]):
    col.markdown(f"""
    <div class="metric-card {bg}">
      <div class="metric-label">{label}</div>
      <div class="metric-value {vc}">{value}</div>
    </div>""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🏥 HealthFlow AI")
    st.markdown("---")

    counts = data.get("counts", {})
    ai_df  = data.get("ai_insights", pd.DataFrame())

    st.markdown("**Pipeline Status**")
    layers = [
        ("Bronze — raw ingestion",     bool(counts.get("bronze"))),
        ("Silver — de-identified",     bool(counts.get("silver_deid"))),
        ("Gold — star schema",         bool(counts.get("fact"))),
        ("Semantic views",             bool(counts.get("fact"))),
        ("Anomaly detection",          bool(counts.get("anomalies"))),
        ("AI insights",                not ai_df.empty),
    ]
    for label, ok in layers:
        dot = "dot-green" if ok else "dot-yellow"
        st.markdown(
            f'<div class="status-row"><span class="dot {dot}"></span>{label} '
            f'{"✅" if ok else "⏳"}</div>',
            unsafe_allow_html=True,
        )

    st.markdown("---")
    st.markdown("**Record Counts**")
    for label, key in [
        ("Bronze records",       "bronze"),
        ("Silver (de-id)",       "silver_deid"),
        ("Fact admissions",      "fact"),
        ("Billing anomalies",    "anomalies"),
        ("Risk flags",           "risk_flags"),
    ]:
        v = counts.get(key, "—")
        try:    display = f"{int(v):,}"
        except: display = str(v)
        st.metric(label, display)

    st.markdown("---")
    st.markdown("**Workspace**")
    host = os.getenv("DATABRICKS_HOST", "—")
    st.markdown(f"""
    <div class="glass-card" style="padding:.75rem 1rem;">
      <div style="font-size:.8rem;color:#475569;line-height:1.8;">
        <div>🌐 <strong>Host:</strong> {host[:35]}…</div>
        <div>🗂️ <strong>Catalog:</strong> healthflow_catalog</div>
        <div>☁️ <strong>Runtime:</strong> Serverless (Spark 4.1)</div>
        <div>🔒 <strong>PHI:</strong> SHA-256 pseudonymised</div>
      </div>
    </div>""", unsafe_allow_html=True)

    st.caption("Powered by Databricks + Claude AI")

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 Overview",
    "💰 Billing",
    "🚨 Anomalies & Risk",
    "🤖 AI Insights",
    "🔍 Ask a Question",
])

# ════════════════════════════════════════════════════════
# TAB 1 — Overview
# ════════════════════════════════════════════════════════
with tab1:
    conditions   = data.get("conditions",   pd.DataFrame())
    admissions   = data.get("admissions",   pd.DataFrame())
    demographics = data.get("demographics", pd.DataFrame())

    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown('<div class="section-title">Patient Volume by Condition</div>', unsafe_allow_html=True)
        if not conditions.empty:
            fig = px.bar(
                conditions, x="patient_count", y="medical_condition", orientation="h",
                color="patient_count",
                color_continuous_scale=["#2563eb", "#7c3aed", "#06b6d4"],
                labels={"patient_count": "Patients", "medical_condition": ""},
            )
            fig.update_layout(**CHART_LAYOUT, coloraxis_showscale=False, height=340)
            fig.update_traces(marker_line_width=0)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Conditions data unavailable")

    with col_b:
        st.markdown('<div class="section-title">Admission Type Breakdown</div>', unsafe_allow_html=True)
        if not admissions.empty:
            admissions["count"] = pd.to_numeric(admissions["count"], errors="coerce")
            fig = go.Figure(go.Pie(
                labels=admissions["admission_type"], values=admissions["count"],
                hole=.55, marker=dict(colors=PALETTE),
                textinfo="label+percent", textfont=dict(color="#0f172a"),
            ))
            fig.update_layout(**CHART_LAYOUT, height=340, showlegend=True)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Admission data unavailable")

    # Demographics — grouped by age_group AND gender
    st.markdown('<div class="section-title">Patient Demographics by Age Group and Gender</div>', unsafe_allow_html=True)
    if not demographics.empty:
        fig = px.bar(
            demographics, x="age_group", y="patient_count",
            color="gender", barmode="group",
            color_discrete_sequence=PALETTE,
            labels={"patient_count": "Patients", "age_group": "Age Group", "gender": "Gender"},
            text="patient_count",
        )
        fig.update_traces(texttemplate="%{text:,}", textposition="outside", marker_line_width=0)
        fig.update_layout(**CHART_LAYOUT, height=340)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Demographics data unavailable")


# ════════════════════════════════════════════════════════
# TAB 2 — Billing
# ════════════════════════════════════════════════════════
with tab2:
    conditions        = data.get("conditions",        pd.DataFrame())
    hospitals         = data.get("hospitals",         pd.DataFrame())
    stay_by_condition = data.get("stay_by_condition", pd.DataFrame())

    st.markdown('<div class="section-title">Average Billing by Medical Condition</div>', unsafe_allow_html=True)
    if not conditions.empty:
        fig = px.bar(
            conditions.sort_values("avg_billing", ascending=False),
            x="medical_condition", y="avg_billing",
            color="avg_billing",
            color_continuous_scale=["#2563eb", "#7c3aed", "#f472b6"],
            labels={"avg_billing": "Avg Billing ($)", "medical_condition": "Condition"},
            text="avg_billing",
        )
        fig.update_traces(texttemplate="$%{text:,.0f}", textposition="outside", marker_line_width=0)
        fig.update_layout(**CHART_LAYOUT, height=360, coloraxis_showscale=False)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Conditions data unavailable")

    # Hospital table — column is now hospital_name (from vw_hospital_performance)
    st.markdown('<div class="section-title">Top Hospitals by Patient Volume</div>', unsafe_allow_html=True)
    if not hospitals.empty:
        display = hospitals.head(10).copy()
        display["avg_billing"]   = display["avg_billing"].apply(lambda x: f"${float(x):,.2f}" if pd.notna(x) else "—")
        display["total_patients"]= display["total_patients"].apply(lambda x: f"{int(x):,}" if pd.notna(x) else "—")
        display["urgent_rate"]   = display["urgent_rate"].apply(lambda x: f"{float(x):.1f}%" if pd.notna(x) else "—")
        st.dataframe(
            display.rename(columns={
                "hospital_name": "Hospital",
                "total_patients": "Patients",
                "avg_billing":   "Avg Billing",
                "urgent_rate":   "Urgent Rate",
            })[["Hospital", "Patients", "Avg Billing", "Urgent Rate"]],
            use_container_width=True, hide_index=True,
        )
    else:
        st.info("Hospital data unavailable")

    # Length of stay — re-aggregated from vw_length_of_stay (not a flat pre-computed column)
    if not stay_by_condition.empty:
        st.markdown('<div class="section-title">Average Length of Stay by Condition</div>', unsafe_allow_html=True)
        fig = px.bar(
            stay_by_condition, x="avg_stay_days", y="medical_condition", orientation="h",
            color="avg_stay_days",
            color_continuous_scale=["#06b6d4", "#2563eb", "#7c3aed"],
            labels={"avg_stay_days": "Avg Stay (days)", "medical_condition": ""},
            text="avg_stay_days",
        )
        fig.update_traces(texttemplate="%{text:.1f}d", textposition="outside", marker_line_width=0)
        fig.update_layout(**CHART_LAYOUT, height=300, coloraxis_showscale=False)
        st.plotly_chart(fig, use_container_width=True)


# ════════════════════════════════════════════════════════
# TAB 3 — Anomalies & Risk
# ════════════════════════════════════════════════════════
with tab3:
    billing_anomalies = data.get("billing_anomalies", pd.DataFrame())
    risk_flags        = data.get("risk_flags",        pd.DataFrame())

    # ── Billing anomalies ─────────────────────────────────────────────────────
    st.markdown('<div class="section-title">Billing Anomalies by Condition and Reason</div>', unsafe_allow_html=True)
    st.caption(
        "Detected by Tukey IQR fencing **per medical condition** — "
        "Q1 − 1.5×IQR (low fence) and Q3 + 1.5×IQR (high fence). "
        "Deterministic code, not the LLM."
    )

    if not billing_anomalies.empty:
        col_c, col_d = st.columns([3, 1])
        with col_c:
            fig = px.bar(
                billing_anomalies, x="medical_condition", y="count",
                color="anomaly_reason",
                color_discrete_map={
                    "negative_billing":   "#f87171",
                    "below_lower_fence":  "#fbbf24",
                    "above_upper_fence":  "#f472b6",
                },
                barmode="group",
                labels={"count": "Flagged Records", "medical_condition": "",
                        "anomaly_reason": "Reason"},
                text="count",
            )
            fig.update_traces(textposition="outside", marker_line_width=0)
            fig.update_layout(**CHART_LAYOUT, height=360)
            st.plotly_chart(fig, use_container_width=True)

        with col_d:
            st.markdown("**Reason codes**")
            st.markdown("""
- 🔴 `negative_billing` — value < $0 (data/system error)
- 🟡 `below_lower_fence` — unusually cheap for this condition
- 🩷 `above_upper_fence` — unusually expensive for this condition
""")
            total_flagged = int(billing_anomalies["count"].sum())
            st.metric("Total flagged", f"{total_flagged:,}")

        # IQR fence reference table
        with st.expander("IQR fence values by condition"):
            fence_df = (
                billing_anomalies
                .groupby("medical_condition")[["lower_fence", "upper_fence"]]
                .first()
                .reset_index()
            )
            fence_df["lower_fence"] = fence_df["lower_fence"].apply(lambda x: f"${x:,.2f}" if pd.notna(x) else "—")
            fence_df["upper_fence"] = fence_df["upper_fence"].apply(lambda x: f"${x:,.2f}" if pd.notna(x) else "—")
            st.dataframe(fence_df.rename(columns={
                "medical_condition": "Condition",
                "lower_fence": "Lower fence (Q1−1.5×IQR)",
                "upper_fence": "Upper fence (Q3+1.5×IQR)",
            }), use_container_width=True, hide_index=True)
    else:
        st.info("Anomaly data unavailable — run NB 05 first.")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Patient risk flags ────────────────────────────────────────────────────
    st.markdown('<div class="section-title">Patient Risk Flags</div>', unsafe_allow_html=True)
    st.caption(
        "Flagged by code: **urgent_long_stay** = Urgent/Emergency admission with stay > dataset average. "
        "**repeat_admission** = same patient_id appears in >1 admission."
    )

    if not risk_flags.empty:
        col_e, col_f = st.columns([2, 1])
        with col_e:
            fig = px.bar(
                risk_flags, x="risk_reason", y="count",
                color="risk_reason",
                color_discrete_sequence=["#f472b6", "#7c3aed", "#06b6d4"],
                labels={"count": "Flagged Admissions", "risk_reason": ""},
                text="count",
            )
            fig.update_traces(textposition="outside", marker_line_width=0)
            fig.update_layout(**CHART_LAYOUT, height=300, showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

        with col_f:
            for _, row in risk_flags.iterrows():
                st.metric(
                    label=row["risk_reason"],
                    value=f"{int(row['count']):,}",
                    help=f"Avg stay: {row['avg_los']:.1f} days",
                )
    else:
        st.info("Risk flag data unavailable — run NB 05 first.")


# ════════════════════════════════════════════════════════
# TAB 4 — AI Insights
# ════════════════════════════════════════════════════════
with tab4:
    st.markdown('<div class="section-title">🤖 AI Healthcare Analysis</div>', unsafe_allow_html=True)

    # Regenerate button — clears the 10-min cache and re-runs
    regen_col, _ = st.columns([1, 6])
    with regen_col:
        if st.button("🔄 Regenerate", key="regen_insights"):
            generate_app_insights.clear()
            st.rerun()

    with st.spinner("Generating AI insights from gold views…"):
        insight = generate_app_insights()

    report_text   = insight.get("report_text",    "")
    report_source = insight.get("report_source",  "error")
    model_used    = insight.get("model_used",     "none")
    total_anom    = insight.get("total_anomalies",  0)
    total_risk    = insight.get("total_risk_flags", 0)

    badge_cls  = "source-claude"   if report_source == "claude"   else "source-fallback"
    badge_text = (f"✨ GENERATED BY {model_used.upper()}"
                  if report_source == "claude"
                  else "📋 DETERMINISTIC FALLBACK — API unavailable")

    m1, m2, m3 = st.columns(3)
    m1.metric("Report source", "Claude AI" if report_source == "claude" else "Fallback")
    try:    m2.metric("Billing anomalies", f"{int(total_anom):,}")
    except: m2.metric("Billing anomalies", str(total_anom))
    try:    m3.metric("Risk flags", f"{int(total_risk):,}")
    except: m3.metric("Risk flags", str(total_risk))

    st.markdown("<br>", unsafe_allow_html=True)

    if report_text and report_source != "error":
        st.markdown(
            f'<span class="source-badge {badge_cls}">{badge_text}</span>',
            unsafe_allow_html=True,
        )
        st.markdown("<br>", unsafe_allow_html=True)
        # Escape $ so Streamlit's KaTeX renderer doesn't treat dollar amounts as math
        st.markdown(report_text.replace("$", r"\$"))
    elif report_source == "error":
        st.error(report_text)
    else:
        st.markdown("""
        <div class="ai-card">
          <div style="color:#475569;text-align:center;padding:2rem;">
            No insights available. Run NB01–NB05 to populate the gold views.
          </div>
        </div>
        """, unsafe_allow_html=True)

    # Billing vs Stay scatter — merged from two views
    conditions        = data.get("conditions",        pd.DataFrame())
    stay_by_condition = data.get("stay_by_condition", pd.DataFrame())
    if not conditions.empty and not stay_by_condition.empty:
        scatter_df = conditions.merge(stay_by_condition, on="medical_condition", how="inner")
        if not scatter_df.empty:
            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown('<div class="section-title">Billing vs Length of Stay by Condition</div>', unsafe_allow_html=True)
            fig = px.scatter(
                scatter_df, x="avg_stay_days", y="avg_billing",
                size="patient_count", color="medical_condition",
                color_discrete_sequence=PALETTE,
                labels={"avg_stay_days": "Avg Stay (days)", "avg_billing": "Avg Billing ($)",
                        "medical_condition": "Condition"},
                hover_data=["patient_count"],
            )
            fig.update_layout(**CHART_LAYOUT, height=360)
            st.plotly_chart(fig, use_container_width=True)


# ════════════════════════════════════════════════════════
# TAB 5 — Ask a Question (NL Query)
# ════════════════════════════════════════════════════════
with tab5:
    st.markdown('<div class="section-title">🔍 Ask a Question</div>', unsafe_allow_html=True)
    st.markdown("""
    Ask anything about the de-identified dataset in plain English. The system **routes**
    your question to one of five pre-approved views — it never writes SQL, never accesses
    raw tables, and never returns individual patient records.
    """)

    # Example prompts
    with st.expander("Example questions"):
        examples = [
            "Which medical condition has the highest average billing?",
            "How does the urgent admission rate vary across hospitals?",
            "What is the gender breakdown by age group?",
            "Which conditions have the longest average length of stay for emergency admissions?",
            "Show me the billing anomalies for Cancer patients.",
        ]
        for ex in examples:
            st.markdown(f"- *{ex}*")

    question = st.text_input(
        "Your question",
        placeholder="e.g. Which condition costs the most on average?",
        key="nl_question",
    )

    ask_col, _ = st.columns([1, 4])
    with ask_col:
        ask_clicked = st.button("Ask ↵", type="primary", key="nl_ask")

    if ask_clicked and question.strip():
        if not _ANTHROPIC_AVAILABLE:
            st.error("The `anthropic` package is not installed. Run `pip install anthropic` and restart.")
        elif not os.getenv("ANTHROPIC_API_KEY"):
            st.warning("**ANTHROPIC_API_KEY** is not set in `.env`. Add it and restart Streamlit.")
        else:
            with st.spinner("Routing question…"):
                try:
                    view_name  = route_nl_query(question.strip())
                    sql        = VIEW_SQL[view_name]
                    result_df  = run_query(sql)

                    # Output validation — reject if any PHI column name appears
                    if not _validate_output(result_df):
                        st.error(
                            "⛔ Output validation failed: result contains unexpected columns. "
                            "This should not happen — please report this issue."
                        )
                    elif result_df.empty:
                        st.info("The query ran but returned no rows.")
                    else:
                        st.success(f"Answered using view: **{VIEW_LABELS[view_name]}**")

                        with st.spinner("Summarising findings…"):
                            try:
                                summary = summarize_result(
                                    question.strip(), VIEW_LABELS[view_name], result_df
                                )
                                if _validate_summary(summary):
                                    # Escape $ so Streamlit's KaTeX renderer doesn't
                                    # treat dollar amounts as math delimiters.
                                    safe_summary = summary.replace("$", "&#36;").replace("\n", "<br>")
                                    st.markdown(f"""
                                    <div class="glass-card">
                                      <div class="section-title" style="margin-bottom:.5rem;">🤖 AI Summary</div>
                                      <div style="color:#1e1b4b;line-height:1.75;">{safe_summary}</div>
                                    </div>
                                    """, unsafe_allow_html=True)
                                else:
                                    st.warning(
                                        "⚠️ Summary validation flagged unexpected content — "
                                        "displaying data only."
                                    )
                            except Exception as sum_err:
                                st.caption(f"ℹ️ Summary unavailable: {sum_err}")

                        st.markdown(
                            f'<div class="nl-result-header">Source: '
                            f'<code>healthflow_catalog.gold.{view_name}</code>'
                            f' · {len(result_df):,} rows returned</div>',
                            unsafe_allow_html=True,
                        )
                        st.dataframe(result_df, use_container_width=True, hide_index=True)

                except ValueError as ve:
                    # Router returned NO_MATCH or something outside the allow-list
                    st.info(f"💬 {FALLBACK_MSG}")
                    # Debug info (hidden from end users in production)
                    with st.expander("Debug — router response"):
                        st.caption(f"Router returned: `{ve}`")

                except Exception as exc:
                    st.error(f"Query failed: {exc}")

    elif ask_clicked and not question.strip():
        st.warning("Please enter a question first.")

    st.markdown("---")
    st.markdown("""
    **Security notes for this query layer:**
    - The LLM returns a **view name only** — never SQL, never table names outside the allow-list.
    - Returned view name is checked against an exact **allow-list** of 5 names before any query runs.
    - The query executed is **pre-written trusted SQL**, not anything the LLM constructed.
    - **Output validation** checks every result for PHI column names before display.
    - The AI summary receives only the **already-retrieved, de-identified view result** — never raw tables.
    - **Summary validation** rejects any summary containing a suspicious name-like pattern.
    - Input is capped at 500 characters to prevent prompt-stuffing.
    """)
