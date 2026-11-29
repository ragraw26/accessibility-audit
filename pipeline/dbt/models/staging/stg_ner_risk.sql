-- Staging: Whisper tokenizer NER fragmentation risk per title.
-- Produced by the batch scorer: pull the entity list from stg_imdb_principals,
-- tokenize each name, score risk = (high + 0.5 * medium) / total names.

with source as (
    select * from {{ source('raw', 'ner_risk_scores') }}
)

select
    imdb_tconst,
    names_tested,
    high_risk_count,
    medium_risk_count,
    error_risk_pct,
    scored_at
from source
