select
    upper(trim(cast(region_id as varchar))) as region_id,
    trim(cast(region_name as varchar)) as region_name
from {{ ref('regions') }}
