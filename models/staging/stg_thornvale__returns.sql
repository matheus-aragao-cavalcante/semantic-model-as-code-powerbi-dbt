select
    upper(trim(cast(return_id as varchar))) as return_id,
    upper(trim(cast(line_id as varchar))) as line_id,
    cast(return_date as date) as return_date,
    cast(returned_quantity as integer) as returned_quantity,
    cast(replacement_quantity as integer) as replacement_quantity,
    lower(trim(cast(reason_code as varchar))) as reason_code,
    upper(trim(cast(restockable as varchar))) = 'Y' as is_restockable
from {{ ref('returns') }}
