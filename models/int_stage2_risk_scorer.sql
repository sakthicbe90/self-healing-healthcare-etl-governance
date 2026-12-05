{{ config(materialized='table') }}

-- Stage 2 & 4: Dynamic Pattern-Based Regulatory & Mosaic PHI Risk Scorer

with drift_events as (
    select * from {{ ref('stg_stage1_drift_detector') }}
),

phi_weights as (
    select * from {{ ref('hipaa_policy_weights') }}
),

bi_lineage as (
    select * from {{ ref('bi_lineage_map') }}
),

-- Count existing quasi-identifiers already present in baseline table
existing_quasi_ids as (
    select count(*) as quasi_id_count
    from {{ ref('baseline_schema_registry') }} b
    inner join phi_weights p
        on lower(b.column_name) like lower(p.column_pattern)
    where p.is_mosaic_trigger = true
),

-- Match drifted columns against wildcard policy patterns (picking highest risk if multiple match)
pattern_matched as (
    select
        d.*,
        coalesce(p.phi_category, case when d.drift_category = 'CLINICAL_UNIT_DRIFT' then 'Clinical_Integrity' else 'Unclassified_Column' end) as risk_domain,
        coalesce(p.risk_weight, case when d.drift_category = 'CLINICAL_UNIT_DRIFT' then 60 else 25 end) as base_regulatory_weight,
        case
            when p.is_mosaic_trigger = true and q.quasi_id_count >= 2 then 40
            else 0
        end as mosaic_phi_penalty,
        row_number() over (partition by d.drift_category, d.column_name, d.observed_spec order by coalesce(p.risk_weight, 0) desc) as rn
    from drift_events d
    left join phi_weights p
        on lower(d.column_name) like lower(p.column_pattern)
    cross join existing_quasi_ids q
),

scored_events as (
    select
        m.drift_category,
        m.column_name,
        m.expected_spec,
        m.observed_spec,
        m.drift_description,
        m.affected_row_count,
        m.risk_domain,
        m.base_regulatory_weight,
        m.mosaic_phi_penalty,
        coalesce(b.downstream_bi_report, 'New_Unmapped_Column') as impacted_bi_report,
        coalesce(b.kpi_name, 'None_Yet') as impacted_kpi,
        coalesce(b.criticality_score, 10) as lineage_blast_radius_score
    from pattern_matched m
    left join bi_lineage b
        on lower(m.column_name) = lower(b.column_name)
    where m.rn = 1
)

select
    *,
    round((base_regulatory_weight + mosaic_phi_penalty) * 0.6 + (lineage_blast_radius_score * 0.4), 1) as composite_risk_score,
    case
        when ((base_regulatory_weight + mosaic_phi_penalty) * 0.6 + (lineage_blast_radius_score * 0.4)) >= 50
            then 'TIER_2_QUARANTINE'
        else 'TIER_1_AUTO_HEAL'
    end as governance_action_tier
from scored_events
