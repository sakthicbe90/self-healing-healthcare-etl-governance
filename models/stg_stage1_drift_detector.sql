{{ config(materialized='table') }}

-- Stage 1: Dynamic Structural Schema Drift & Clinical Unit Mutation Detector

with incoming_columns as (
    select
        table_name,
        column_name,
        data_type as actual_data_type
    from `healthcare-etl-governance.raw_healthcare.INFORMATION_SCHEMA.COLUMNS`
    where table_name = 'raw_patient_labs_drifted'
),

baseline_registry as (
    select * from {{ ref('baseline_schema_registry') }}
),

schema_drift_events as (
    select
        'SCHEMA_DRIFT' as drift_category,
        coalesce(i.column_name, b.column_name) as column_name,
        coalesce(b.expected_data_type, 'UNEXPECTED_NEW_COLUMN') as expected_spec,
        coalesce(i.actual_data_type, 'MISSING_DROPPED_COLUMN') as observed_spec,
        case
            when b.column_name is null then 'New unapproved column injected by vendor'
            when i.column_name is null then 'Required baseline column dropped by vendor'
            when b.expected_data_type != i.actual_data_type then 'Data type mutation detected'
            else 'COMPLIANT'
        end as drift_description,
        0 as affected_row_count
    from incoming_columns i
    full outer join baseline_registry b
        on lower(i.column_name) = lower(b.column_name)
    where b.column_name is null
       or i.column_name is null
       or b.expected_data_type != i.actual_data_type
),

unit_rule as (
    select expected_unit
    from baseline_registry
    where column_name = 'lab_unit'
      and expected_unit != 'NONE'
    limit 1
),

clinical_unit_drift_events as (
    select
        'CLINICAL_UNIT_DRIFT' as drift_category,
        'lab_unit' as column_name,
        u.expected_unit as expected_spec,
        r.lab_unit as observed_spec,
        concat('Silent clinical unit shift detected for ', r.lab_name, ': expected ', u.expected_unit, ' but got ', r.lab_unit) as drift_description,
        count(*) as affected_row_count
    from {{ source('raw_healthcare', 'raw_patient_labs_drifted') }} r
    cross join unit_rule u
    where r.lab_unit != u.expected_unit
    group by u.expected_unit, r.lab_unit, r.lab_name
)

select * from schema_drift_events
union all
select * from clinical_unit_drift_events
