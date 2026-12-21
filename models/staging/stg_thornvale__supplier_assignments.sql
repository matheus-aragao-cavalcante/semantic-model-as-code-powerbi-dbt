select
    upper(trim(cast(sku_id as varchar))) as sku_id,
    upper(trim(cast(supplier_id as varchar))) as supplier_id,
    trim(cast(supplier_name as varchar)) as supplier_name,
    cast(valid_from as date) as valid_from,
    cast(
        coalesce(
            lead(cast(valid_from as date)) over (partition by sku_id order by cast(valid_from as date)),
            cast('9999-12-31' as date)
        ) as date
    ) as valid_to
from {{ ref('supplier_assignments') }}
