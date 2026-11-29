-- SCD Type 2 history of accessibility status.
-- When a platform adds audio description to a title, the old row closes
-- and a new one opens. Coverage-over-time is the most valuable query this
-- system answers, and it only exists if history is captured from day one.

{% snapshot accessibility_status_history %}
{{
    config(
        target_schema='snapshots',
        unique_key="title_key || '-' || platform_key",
        strategy='check',
        check_cols=['captions_documented', 'ad_documented', 'ner_error_risk_pct'],
    )
}}
select * from {{ ref('fct_accessibility_status') }}
{% endsnapshot %}
