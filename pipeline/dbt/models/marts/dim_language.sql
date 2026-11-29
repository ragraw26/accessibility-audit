-- Language dimension with US speaker population for gap prioritization.
-- Population figures: ACS 2024, loaded as the language_population seed.

select
    {{ dbt_utils.generate_surrogate_key(['iso_code']) }} as language_key,
    iso_code,
    english_name,
    us_home_speakers
from {{ ref('language_population') }}
