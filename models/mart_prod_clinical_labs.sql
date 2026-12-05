{{ config(materialized='table') }}

-- Stage 3A: Automated Zero-Touch Split-Stream Production Mart
-- Dynamically queries int_stage2_risk_scorer to exclude TIER_2_QUARANTINE columns
-- and automatically includes TIER_1_AUTO_HEAL columns without manual SQL edits!

{% set quarantine_query %}
    select distinct lower(column_name)
    from {{ ref('int_stage2_risk_scorer') }}
    where governance_action_tier = 'TIER_2_QUARANTINE'
      and drift_category = 'SCHEMA_DRIFT'
{% endset %}

{% if execute %}
    {% set quarantined_cols = run_query(quarantine_query).columns[0].values() %}
{% else %}
    {% set quarantined_cols = [] %}
{% endif %}

{% set all_columns = adapter.get_columns_in_relation(source('raw_healthcare', 'raw_patient_labs_drifted')) %}

select
    {% for col in all_columns if col.name | lower not in quarantined_cols %}
        {{ col.name }}{% if not loop.last %},{% endif %}
    {% endfor %}
from {{ source('raw_healthcare', 'raw_patient_labs_drifted') }}
where lab_unit in (
    select expected_unit
    from {{ ref('baseline_schema_registry') }}
    where column_name = 'lab_unit'
)
