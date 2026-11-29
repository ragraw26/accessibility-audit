-- One row per canonical platform. All raw provider-name variants map here
-- through the platform_name_map seed, so normalization lives in exactly one place.

with map as (
    select * from {{ ref('platform_name_map') }}
)

select distinct
    {{ dbt_utils.generate_surrogate_key(['canonical_name']) }} as platform_key,
    canonical_name,
    platform_type                          -- svod | avod | fast
from map
