-- Staging: IMDb public datasets (datasets.imdb.com), principals joined to names.
-- This feeds the named-entity list per title for NER caption-risk scoring.

with principals as (
    select * from {{ source('raw', 'imdb_title_principals') }}
),

names as (
    select * from {{ source('raw', 'imdb_name_basics') }}
)

select
    p.tconst              as imdb_tconst,
    p.category,                           -- actor | actress | director | ...
    n.primary_name,
    p.characters                          -- JSON array of character names, the key NER input
from principals p
join names n on n.nconst = p.nconst
where p.category in ('actor', 'actress', 'self')
