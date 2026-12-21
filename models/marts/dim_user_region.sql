select
    cast(row_number() over (order by map.user_email, regions.region_key) as integer) as user_region_key,
    map.user_email,
    regions.region_key
from {{ ref('stg_thornvale__user_region_map') }} as map
inner join {{ ref('dim_region') }} as regions on map.region_id = regions.region_id
