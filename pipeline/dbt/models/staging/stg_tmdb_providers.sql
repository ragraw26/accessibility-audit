-- Staging: TMDb US watch-provider availability, one row per title x raw provider name
-- Provider names are NOT normalized here; that happens in dim_platform via the seed.

with source as (
    select * from {{ source('raw', 'tmdb_watch_providers') }}
)

select
    tmdb_id,
    provider_name_raw,
    provider_category,                    -- flatrate | ads | free
    ingested_at
from source
where country_code = 'US'
