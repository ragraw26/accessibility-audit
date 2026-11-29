-- One row per canonical title. TMDb is the spine; IMDb tconst attached when resolvable.

select
    {{ dbt_utils.generate_surrogate_key(['tmdb_id']) }} as title_key,
    tmdb_id,
    imdb_tconst,
    title,
    media_type,
    original_language,
    genres,
    release_date
from {{ ref('stg_tmdb_titles') }}
