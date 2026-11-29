-- Grain: one row per title x platform x observation date.
-- UNKNOWN is a value, not a null: "no public documentation found" is a finding.

with providers as (
    select
        p.tmdb_id,
        m.canonical_name,
        p.ingested_at::date as observed_at
    from {{ ref('stg_tmdb_providers') }} p
    join {{ ref('platform_name_map') }} m
      on p.provider_name_raw = m.raw_name
),

adp as (
    select
        a.adp_title,
        m.canonical_name,
        a.ad_confirmed
    from {{ ref('stg_adp_titles') }} a
    join {{ ref('platform_name_map') }} m
      on a.provider_name_raw = m.raw_name
)

select
    t.title_key,
    pl.platform_key,
    pr.observed_at,

    coalesce(cap.captions_documented, 'UNKNOWN')   as captions_documented,
    case
        when adp.ad_confirmed is true  then 'TRUE'
        when adp.ad_confirmed is false then 'FALSE'
        else 'UNKNOWN'
    end                                            as ad_documented,
    case
        when adp.ad_confirmed is not null then 'adp.acb.org'
        when cap.captions_documented is not null then 'manual public research'
        else 'no source found'
    end                                            as ad_source,

    ner.error_risk_pct                             as ner_error_risk_pct

from providers pr
join {{ ref('dim_title') }} t        on t.tmdb_id = pr.tmdb_id
join {{ ref('dim_platform') }} pl    on pl.canonical_name = pr.canonical_name
left join adp                        on adp.adp_title = t.title and adp.canonical_name = pr.canonical_name
left join {{ ref('stg_caption_research') }} cap
       on cap.tmdb_id = pr.tmdb_id and cap.canonical_name = pr.canonical_name
left join {{ ref('stg_ner_risk') }} ner
       on ner.imdb_tconst = t.imdb_tconst
