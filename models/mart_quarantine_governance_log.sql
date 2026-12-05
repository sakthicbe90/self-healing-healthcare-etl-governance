{{ config(materialized='table') }}

-- Stage 3B & Stage 4: Central Quarantine & Downstream Power BI Alert Feed

select
    current_timestamp() as evaluated_at,
    'raw_patient_labs_drifted' as source_table,
    drift_category,
    column_name,
    expected_spec,
    observed_spec,
    drift_description,
    risk_domain,
    composite_risk_score,
    governance_action_tier,
    impacted_bi_report,
    impacted_kpi,
    lineage_blast_radius_score,
    case
        when governance_action_tier = 'TIER_2_QUARANTINE'
            then concat('ACTION REQUIRED: Column/rows isolated in Staging. Protected KPI: ', impacted_kpi)
        else 'AUTO-HEALED: Low-risk schema evolution applied to Production without downtime.'
    end as bi_analyst_notification
from {{ ref('int_stage2_risk_scorer') }}
order by composite_risk_score desc
