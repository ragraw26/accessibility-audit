-- Staging: Audio Description Project directory results
-- ADP is the source of record for audio description PRESENCE.
-- It does not cover caption accuracy or per-title caption languages.

with source as (
    select * from {{ source('raw', 'adp_directory') }}
)

select
    adp_title,
    provider_name_raw,
    ad_confirmed,                         -- boolean: title found in ADP for this provider
    ad_language,
    checked_at
from source
