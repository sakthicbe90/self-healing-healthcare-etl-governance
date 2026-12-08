import os
import json
import pandas as pd
from datetime import datetime, timezone
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

class SemanticClassification(BaseModel):
    column_or_unit: str
    phi_category: str = Field(
        description="Must be one of: Direct_Identifier, Quasi_Identifier, Clinical_Unit_Drift, Benign_Metadata"
    )
    is_mosaic_trigger: bool
    recommended_risk_weight: int
    confidence_score: float
    policy_note: str

class RemediationPlan(BaseModel):
    suggested_dbt_sql_patch: str
    engineering_summary: str
    power_bi_stakeholder_brief: str

def generate_safe_column_profile(df: pd.DataFrame, col: str) -> dict:
    series = df[col].dropna().astype(str)
    sample_patterns = (
        series.head(10)
        .str.replace(r"[0-9]", "9", regex=True)
        .str.replace(r"[A-Za-z]", "A", regex=True)
        .unique()
        .tolist()
    )
    safe_vocab = (
        series.unique().tolist()[:5]
        if (series.nunique() <= 5 and series.str.len().max() <= 10)
        else ["<REDACTED_HIGH_CARDINALITY>"]
    )
    return {
        "column_name": col,
        "inferred_dtype": str(df[col].dtype),
        "masked_format_patterns": sample_patterns,
        "low_cardinality_vocab": safe_vocab,
    }

class HealthcareDriftGovernanceAgent:
    def __init__(self, repo_root: str = "."):
        self.repo_root = repo_root
        self.baseline_seed_path = os.path.join(repo_root, "seeds", "baseline_schema_registry.csv")
        self.policy_seed_path = os.path.join(repo_root, "seeds", "hipaa_policy_weights.csv")
        sample_dir = "sample data" if os.path.exists(os.path.join(repo_root, "sample data")) else "sample_data"
        self.drifted_batch_path = os.path.join(repo_root, sample_dir, "raw_patient_labs_drifted.csv.txt")
        self.state_file_path = os.path.join(repo_root, "agents", "cumulative_mosaic_state.json")

        self.client = genai.Client()
        self.model_id = "gemini-3.5-flash-lite"

    def load_mosaic_state(self) -> dict:
        if os.path.exists(self.state_file_path):
            with open(self.state_file_path, "r") as f:
                return json.load(f)
        return {
            "active_production_quasi_identifiers": {
                "birth_year": {"phi_category": "Quasi_Identifier", "added_in_batch": "Baseline_Approved"},
                "gender": {"phi_category": "Quasi_Identifier", "added_in_batch": "Baseline_Approved"},
            },
            "audit_history": [],
        }

    def save_mosaic_state(self, state: dict):
        os.makedirs(os.path.dirname(self.state_file_path), exist_ok=True)
        with open(self.state_file_path, "w") as f:
            json.dump(state, f, indent=2)

    def detect_unregistered_drift(self) -> list[dict]:
        baseline_df = pd.read_csv(self.baseline_seed_path)
        incoming_df = pd.read_csv(self.drifted_batch_path)

        known_cols = set(baseline_df["column_name"].str.lower())
        drift_profiles = []

        for col in incoming_df.columns:
            if col.lower() not in known_cols:
                drift_profiles.append(generate_safe_column_profile(incoming_df, col))

        if "lab_unit" in incoming_df.columns and "expected_unit" in baseline_df.columns:
            allowed_units = {
                u for u in baseline_df["expected_unit"].dropna().unique() if str(u).upper() != "NONE"
            }
            incoming_units = set(incoming_df["lab_unit"].dropna().unique())
            unexpected_units = incoming_units - allowed_units
            if unexpected_units:
                drift_profiles.append({
                    "column_name": "lab_unit",
                    "unexpected_values": list(unexpected_units),
                    "expected_baseline_units": list(allowed_units),
                })

        return drift_profiles

    def classify_drift_with_llm(self, drift_profiles: list[dict], mosaic_state: dict) -> list[SemanticClassification]:
        if not drift_profiles:
            return []

        existing_qids = mosaic_state.get("active_production_quasi_identifiers", {})
        prompt = f"""
        You are a Healthcare Data Governance & HIPAA Compliance AI Agent.
        HISTORICAL PRODUCTION STATE (Quasi-identifiers ALREADY in Production):
        {json.dumps(existing_qids, indent=2)}

        CURRENT BATCH DRIFT PROFILES:
        {json.dumps(drift_profiles, indent=2)}

        Classify each drifted column or unexpected unit value:
        - Use 'Direct_Identifier' (weight 85-90) for SSN, MRN, full name, phone, email.
        - Use 'Clinical_Unit_Drift' (weight 85-90) for mutated lab measurement units (e.g., mmol/L vs mg/dL).
        - Use 'Quasi_Identifier' (weight 15-45, is_mosaic_trigger=true) for ZIP/postal codes, birth year, DOB, gender, dates.
        - Use 'Benign_Metadata' (weight 5-10, is_mosaic_trigger=false) for safe operational columns like language or notes.
        """

        import time
        response = None
        for attempt in range(4):
            try:
                response = self.client.models.generate_content(
                    model=self.model_id,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=list[SemanticClassification],
                        temperature=0.1,
                    ),
                )
                break
            except Exception as e:
                if "503" in str(e) and attempt < 3:
                    wait_s = 5 * (attempt + 1)
                    print(f"⏳ Gemini 503 high demand—retrying in {wait_s}s (attempt {attempt+1}/4)...")
                    time.sleep(wait_s)
                else:
                    print("⚠️ LLM unavailable after retries—engaging HIPAA Fail-Closed Quarantine Fallback!")
                    return [
                        SemanticClassification(
                            column_or_unit=p.get("unexpected_values", [p["column_name"]])[0],
                            phi_category="Clinical_Unit_Drift" if "unexpected_values" in p else "Quasi_Identifier",
                            is_mosaic_trigger=("unexpected_values" not in p),
                            recommended_risk_weight=85,
                            confidence_score=0.0,
                            policy_note="Fail-Closed Guardrail: LLM 503 Unavailable; quarantined pending human steward review."
                        )
                        for p in drift_profiles
                    ]
        return [SemanticClassification(**item) for item in json.loads(response.text)]

    def sync_llm_findings_and_mosaic_state(
        self, classifications: list[SemanticClassification], mosaic_state: dict, batch_id: str = "Batch_B002"
    ):
        policy_df = pd.read_csv(self.policy_seed_path)
        existing_patterns = set(policy_df["column_pattern"].str.lower())
        active_qids = mosaic_state["active_production_quasi_identifiers"]

        next_rule_num = len(policy_df) + 1
        new_rows = []

        for item in classifications:
            col_key = item.column_or_unit.lower()
            pattern = f"%{col_key}%"
            safe_weight = item.recommended_risk_weight if item.confidence_score >= 0.80 else max(item.recommended_risk_weight, 85)

            projected_qids = set(active_qids.keys())
            if item.is_mosaic_trigger:
                projected_qids.add(col_key)

            cumulative_mosaic_triggered = item.is_mosaic_trigger and len(projected_qids) >= 3
            note_prefix = f"[AI Conf: {item.confidence_score:.2f}] "

            if cumulative_mosaic_triggered:
                note_prefix += f"[SLOW-DRIP MOSAIC ALERT: {len(projected_qids)}th QID with {list(active_qids.keys())}] "
                print(f"🛑 [Slow-Drip Mosaic Alert] '{col_key}' crosses >=3 QID threshold with {list(active_qids.keys())}!")
            elif item.is_mosaic_trigger:
                active_qids[col_key] = {"phi_category": item.phi_category, "added_in_batch": batch_id}
                print(f"📝 [Mosaic State Updated] '{col_key}' added to Production memory ({len(active_qids)}/3 QIDs).")

            if pattern not in existing_patterns:
                new_rows.append({
                    "rule_id": f"R{next_rule_num:02d}",
                    "column_pattern": pattern,
                    "phi_category": item.phi_category,
                    "risk_weight": safe_weight,
                    "is_mosaic_trigger": str(item.is_mosaic_trigger).lower(),
                    "policy_note": note_prefix + item.policy_note,
                })
                next_rule_num += 1

        if new_rows:
            updated_df = pd.concat([policy_df, pd.DataFrame(new_rows)], ignore_index=True)
            updated_df.to_csv(self.policy_seed_path, index=False)
            print(f"✅ Updated {self.policy_seed_path} with {len(new_rows)} new rule(s).")

        mosaic_state["audit_history"].append({
            "batch_id": batch_id,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "evaluated_items": [c.column_or_unit for c in classifications],
        })
        self.save_mosaic_state(mosaic_state)

    def generate_remediation_and_bi_alerts(self, classifications: list[SemanticClassification], mosaic_state: dict):
        high_risk_items = [
            c for c in classifications
            if c.recommended_risk_weight >= 45 or c.is_mosaic_trigger or c.confidence_score < 0.80
        ]
        if not high_risk_items:
            return

        prompt = f"""
        The stateful Neuro-Symbolic dbt guardrail quarantined high-risk drift events in `mart_quarantine_governance_log`.
        Current Production Quasi-Identifiers on file: {list(mosaic_state['active_production_quasi_identifiers'].keys())}
        Quarantined Drift Events:
        {json.dumps([item.model_dump() for item in high_risk_items], indent=2)}

        1. Write a BigQuery/dbt SQL snippet to normalize clinical units or mask/drop the quasi-identifier in `mart_prod_clinical_labs.sql`.
        2. Write a technical summary for the Data Engineer.
        3. Write a plain-English alert for the Power BI Clinical Operations Dashboard owner.
        """

        response = self.client.models.generate_content(
            model=self.model_id,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=RemediationPlan,
                temperature=0.2,
            ),
        )
        plan = RemediationPlan(**json.loads(response.text))

        print("\n" + "=" * 65)
        print("🚨 TIER 2 QUARANTINE: STATEFUL AI REMEDIATION & BI BRIEF")
        print("=" * 65)
        print(f"\n📊 [Power BI Owner Alert]:\n{plan.power_bi_stakeholder_brief}")
        print(f"\n🛠️  [Data Engineer Summary]:\n{plan.engineering_summary}")
        print(f"\n💻 [Proposed dbt SQL Remediation Patch]:\n{plan.suggested_dbt_sql_patch}\n")

if __name__ == "__main__":
    agent = HealthcareDriftGovernanceAgent(repo_root=".")
    mosaic_state = agent.load_mosaic_state()

    print("🔍 Step 0: Scanning incoming batch against baseline & historical Mosaic state...")
    drift_profiles = agent.detect_unregistered_drift()

    if drift_profiles:
        print(f"🧠 Step 1 (Neuro): Evaluating {len(drift_profiles)} drift event(s) with cross-batch Mosaic memory...")
        ai_classifications = agent.classify_drift_with_llm(drift_profiles, mosaic_state)
        agent.sync_llm_findings_and_mosaic_state(ai_classifications, mosaic_state, batch_id="Batch_B002")
        agent.generate_remediation_and_bi_alerts(ai_classifications, mosaic_state)
    else:
        print("✅ No unregistered drift detected.")
