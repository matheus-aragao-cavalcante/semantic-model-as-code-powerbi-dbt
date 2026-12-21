-- Invariant: each region appears in the security mapping, so the Regional Manager role never sees an orphan region.
select regions.region_key
from {{ ref('dim_region') }} as regions
left join {{ ref('dim_user_region') }} as security on regions.region_key = security.region_key
where security.region_key is null
