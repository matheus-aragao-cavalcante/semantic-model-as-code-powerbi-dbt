select
    lower(trim(cast(user_email as varchar))) as user_email,
    upper(trim(cast(region_id as varchar))) as region_id
from {{ ref('user_region_map') }}
