# 🛡️ Policy-Driven, Risk-Tiered AI Governance for Self-Healing Healthcare ETL Pipelines
### From Source Ingestion to Downstream Reporting Transparency

**`License: Apache 2.0`** &nbsp;•&nbsp; **`Stack: dbt | BigQuery | Power BI`** &nbsp;•&nbsp; **`Domain: Healthcare ETL & HIPAA Governance`**

[![DOI](https://zenodo.org/badge/github/1484297173.svg)](https://doi.org/10.5281/zenodo.24875288)
![Static Badge](https://img.shields.io/badge/ORCID-0009--0001--6383--2328-A6CE39)


An **Active Metadata Control Plane** for HIPAA-compliant automated ingestion that balances **zero-downtime schema evolution** with strict **PHI privacy protection** and **clinical/billing data integrity**.

---

## 📌 Problem Statement

Healthcare organizations depend on external vendor data feeds (such as **HL7 FHIR**, **X12 claims**, and **laboratory files**) to populate enterprise staging databases and business intelligence (BI) reporting layers. Unannounced vendor schema changes routinely break ETL pipelines or silently corrupt clinical and financial analytics.

While modern AI agents can auto-heal schema drift, unchecked autonomous fixes in healthcare risk violating **HIPAA privacy boundaries**, exposing **Protected Health Information (PHI)**, and distorting downstream clinical or billing metrics. Conversely, requiring manual human approval for every minor structural update creates severe operational bottlenecks across siloed healthcare IT teams.

---

## 🏗️ System Architecture

![Policy-Driven, Risk-Tiered AI Governance for Self-Healing Healthcare ETL Pipelines](assets/architecture_diagram?v=2.png)

---

## ⚙️ 4-Step Governance Solution

* **Step 1 — Source-to-Staging Drift Detection (`stg_stage1_drift_detector.sql`):** Compares incoming external vendor feeds (HL7 FHIR, X12 claims, lab files) against the registered baseline schema (`INFORMATION_SCHEMA.COLUMNS`) to isolate structural changes (added, renamed, or dropped columns) and silent data-type or clinical unit mutations (`mg/dL` vs. `mmol/L`).
* **Step 1.5 — Neuro-Symbolic AI Semantic Resolver & Cross-Batch Memory (`agents/drift_governance_agent.py`):** Before mathematical risk scoring runs, a privacy-safe Python LLM agent (Gemini Structured Outputs) profiles any unknown columns or mutated units using masked structural patterns (`99999`, `AAAAA`—zero raw PHI exposed). It resolves obfuscated vendor names (e.g., `pt_pstl_cd_5` $\rightarrow$ `ZIP`), checks longitudinal **Slow-Drip Mosaic State Memory** (`cumulative_mosaic_state.json`) across prior batches to catch incremental quasi-identifier accumulation ($\ge 3$ identifiers), and dynamically updates `seeds/hipaa_policy_weights.csv` (failing closed with `risk_weight = 85` if confidence $< 0.80$ or the API is unavailable).
* **Step 2 — Active Data Dictionary & Weighted Risk Rating (`int_stage2_risk_scorer.sql`):** Cross-checks every detected change against wildcard regulatory patterns and the Enterprise Data Dictionary to calculate a **Weighted Regulatory & Semantic Risk Score**, evaluating direct PHI (`%ssn%`, `%mrn%`), indirect **"Mosaic PHI"** combinations (`ZIP + birth year + gender`), and billing/clinical sensitivity.
* **Step 3 — Threshold-Based Action Gate & Production Promotion (`mart_prod_clinical_labs.sql`):** Uses zero-touch dbt Jinja (`run_query` + `adapter.get_columns_in_relation`) to split incoming feeds in real time:
  * **Below Risk Threshold (`Tier 1 — Safe`):** Automatically reconciles low-risk schema evolution, passes automated data-quality checks in Staging, and promotes directly to Production without downtime.
  * **At or Above Risk Threshold (`Tier 2 — High Risk`):** Quarantines affected columns and mutated clinical rows in Staging (`mart_quarantine_governance_log.sql`) and alerts the Data Steward and Data Engineer for review, approval, and remediation before promotion.
* **Step 4 — Selective Field-Level Downstream Notification:** Uses **Column-Level Lineage** (`bi_lineage_map.csv`) to send targeted notifications strictly to the specific downstream pipelines, Power BI dashboards, and report owners that depend on the changed fields—preventing alert fatigue across unaffected teams.

---

## 🧮 Composite Risk Scoring Formula

Every intercepted schema or semantic mutation is quantified using a weighted regulatory, privacy, and downstream lineage blast-radius model:

$$R = 0.6 \times (W_{\text{regulatory}} + P_{\text{mosaic}}) + 0.4 \times S_{\text{lineage}}$$

* **$W_{\text{regulatory}}$**: Base HIPAA Safe Harbor or clinical/billing integrity risk weight (`5` to `90`).
* **$P_{\text{mosaic}}$**: Composite re-identification penalty (`+40`) triggered when a geographic quasi-identifier (`%zip%`, `%postal%`) joins a staging table already containing $\ge 2$ demographic quasi-identifiers (`birth_year`, `gender`).
* **$S_{\text{lineage}}$**: Downstream BI KPI blast-radius criticality score (`10` to `95`).
* **Configurable Guardrail Threshold ($\tau = 50.0$)**: Events with $R < 50.0$ execute **`TIER_1_AUTO_HEAL`**; events with $R \ge 50.0$ trigger **`TIER_2_QUARANTINE`**.

---
## 🧠 Neuro-Symbolic AI Agent Layer (`agents/drift_governance_agent.py`)

To handle obfuscated vendor schemas and longitudinal privacy risks that static SQL regex rules cannot catch, the control plane pairs **Gemini Structured Outputs (Neuro)** with **deterministic dbt SQL guardrails (Symbolic)**:

* **Zero-PHI Privacy-Safe Profiling:** Before calling the LLM, incoming columns are profiled into structural format masks (`99999`, `AAAAA`) and low-cardinality vocabularies—ensuring raw patient values never leave the warehouse environment.
* **Cross-Batch "Slow-Drip" Mosaic State Memory (`cumulative_mosaic_state.json`):** Vendors often trickle quasi-identifiers across separate monthly feeds (`birth_year` in Batch 1 $\rightarrow$ `gender` in Batch 2 $\rightarrow$ `patient_zip5` in Batch 3). The agent maintains stateful longitudinal memory of all active Production quasi-identifiers and automatically triggers the $+40$ Mosaic penalty the moment a new column pushes the cumulative table count to $\ge 3$ identifiers.
* **Fail-Closed HIPAA Resilience:** If the LLM returns low classification confidence ($< 0.80$) or experiences an API outage (`503`), the agent automatically fails closed (`risk_weight = 85`) into **TIER_2_QUARANTINE**—ensuring AI availability never compromises HIPAA compliance.
* **Automated Remediation & Power BI Stakeholder Briefs:** For every quarantined event, the agent generates a ready-to-review dbt SQL normalization patch (e.g., converting `mmol/L` glucose to `mg/dL` via `18.0182`) alongside a plain-English impact brief for downstream Power BI report owners.
> **Architectural Boundary (Why the LLM Never Writes Directly to Production):**
> The Python LLM agent (`drift_governance_agent.py`) operates strictly as a **semantic policy advisor**, never as an unchecked autonomous writer. It classifies obfuscated column names and unit mutations, updates `seeds/hipaa_policy_weights.csv` and `agents/cumulative_mosaic_state.json`, and drafts SQL patches for human review. Your **deterministic dbt SQL/Jinja models** remain the sole execution gate enforcing $R \ge 50.0$ before any data touches Production.

---

## 📊 Prototype Validation & Benchmark Results

Validated against a multi-anomaly synthetic healthcare lab batch (`raw_patient_labs_drifted.csv`) simulating three simultaneous real-world vendor mutations:

| Intercepted Event | Drift Category | Composite Risk Score (\(R\)) | Automated Governance Decision | Downstream Clinical & Business Impact |
| :--- | :--- | :---: | :---: | :--- |
| **`lab_unit` (`mmol/L`)** | `CLINICAL_UNIT_DRIFT` | **74.0** | `TIER_2_QUARANTINE` | Blocked 2 unit-mutated rows, preserving accurate Production `Avg Glucose (116.33 mg/dL)`. |
| **`patient_zip5`** | `SCHEMA_DRIFT` | **55.0** | `TIER_2_QUARANTINE` | Stripped quasi-identifier before Production to prevent HIPAA Mosaic re-identification. |
| **`preferred_language`** | `SCHEMA_DRIFT` | **7.0** | `TIER_1_AUTO_HEAL` | Auto-healed into Production mart with zero pipeline downtime or manual SQL edits. |

### Downstream Power BI Governance & Clinical Operations Monitor
![Power BI Governance Dashboard](assets/Power_BI_Report.png)

### Automated dbt Active Metadata Lineage DAG
![dbt Lineage Graph](assets/risk_score_lineage.png)

---
## 🔬 Research Scope & Methodology Disclosure

* **Proof-of-Concept Scope:** This initial release (`v1.0.0`) is an early-stage architectural prototype validated against synthetic healthcare laboratory feeds (`Batch B001` and `Batch B002`). It serves as a reproducible research baseline rather than a production-certified clinical deployment. Comprehensive threshold sensitivity analysis ($\tau$), real-world HL7 FHIR/X12 stress testing, and formal empirical evaluations are planned as part of upcoming research.
* **Authorship & AI Assistance:** The core research problem, hybrid risk-tiered governance model (selective auto-healing vs. human-in-the-loop quarantine), and Mosaic PHI risk-scoring concept were conceived by the author. Generative AI tools were used to assist in drafting and structuring the `dbt` SQL models, Jinja split-stream logic, and documentation; all generated code and validation benchmarks were reviewed, tested, and verified by the author.

---
## 🧠 Neuro-Symbolic AI Agent Layer (`agents/drift_governance_agent.py`)

To handle obfuscated vendor schemas and longitudinal privacy risks that static SQL regex rules cannot catch, the control plane pairs **Gemini Structured Outputs (Neuro)** with **deterministic dbt SQL guardrails (Symbolic)**:

* **Zero-PHI Privacy-Safe Profiling:** Incoming columns are converted into structural format masks (`99999`, `AAAAA`) and low-cardinality vocabularies before calling Gemini—ensuring raw patient data never leaves the warehouse environment.
* **Cross-Batch "Slow-Drip" Mosaic State Memory (`agents/cumulative_mosaic_state.json`):** Tracks quasi-identifiers longitudinally across separate batches (`birth_year` $\rightarrow$ `gender` $\rightarrow$ `patient_zip5`) and automatically triggers the $+40$ Mosaic penalty the moment a new column pushes the cumulative table count to $\ge 3$ quasi-identifiers.
* **Fail-Closed HIPAA Resilience:** If the LLM returns low confidence ($< 0.80$) or experiences an API outage (`503`), the agent automatically fails closed (`risk_weight = 85`) into **TIER_2_QUARANTINE**.
* **Automated Remediation & BI Stakeholder Briefs:** Drafts ready-to-review dbt SQL normalization patches (e.g., converting `mmol/L` glucose to `mg/dL` via `18.0182`) alongside plain-English impact briefs for downstream Power BI report owners.

### 🚀 Quickstart: Running the AI Governance Agent

1. **Clone the repository and install dependencies:**
   ```bash
   git clone https://github.com
   cd self-healing-healthcare-etl-governance
   pip install -r requirements.txt
   ```

2. **Set your Gemini API key** (get a free key from [Google AI Studio](https://google.com)):
   ```bash
   export GEMINI_API_KEY="your_gemini_api_key"
   ```

3. **Run the Neuro-Symbolic Drift Agent:**
   ```bash
   python agents/drift_governance_agent.py
   ```
   *This scans `sample data/raw_patient_labs_drifted.csv.txt`, updates `seeds/hipaa_policy_weights.csv` and `agents/cumulative_mosaic_state.json`, and outputs the SQL remediation patch + Power BI owner alert.*

4. **Execute the deterministic dbt split-stream gate:**
   ```bash
   dbt seed && dbt run
   ```
   *dbt reads the AI-updated risk weights to auto-heal low-risk columns (`preferred_language`, $R = 7.0$) into Production while quarantining high-risk drift (`mmol/L`, $R = 74.0$ and `patient_zip5`, $R = 55.0$).*

---
## 📂 Repository Structure

```text
├── agents/                      # LLM drift classifier & state memory
├── seeds/                       # Baseline schema, policies, and lineage maps
├── models/                      # dbt staging, staging-to-prod, and quarantine models
├── sample data/                 # Baseline and drifted batch samples
├── assets/                      # Architecture diagrams, Power BI views, and DAGs
└── requirements.txt             # Python dependencies for the governance agent
```
---

