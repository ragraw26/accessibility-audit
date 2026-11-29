-- Staging: TMDb title metadata, one row per title
-- Source: TMDb public API pull landed as raw JSON, flattened upstream to raw.tmdb_titles

with source as (
    select * from {{ source('raw', 'tmdb_titles') }}
)

select
    tmdb_id,
    imdb_tconst,                          -- join key to IMDb datasets when present
    title,
    media_type,                           -- movie | tv
    original_language,                    -- ISO 639-1
    genres,
    release_date,
    ingested_at
from source
