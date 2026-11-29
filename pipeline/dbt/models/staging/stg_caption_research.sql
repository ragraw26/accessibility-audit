-- Staging: manually researched caption presence and languages (v0.1 stopgap).
-- This is the model that gets replaced by scheduled platform-docs ingestion
-- at v0.2; keeping it as an explicit staging model makes the swap a one-file change.

with source as (
    select * from {{ source('raw', 'caption_research') }}
)

select
    tmdb_id,
    canonical_name,
    captions_documented,                  -- 'TRUE' | 'FALSE' | 'UNKNOWN'
    caption_languages,
    researched_at
from source
