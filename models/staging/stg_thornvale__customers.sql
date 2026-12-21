select
    upper(trim(cast(customer_id as varchar))) as customer_id,
    trim(cast(customer_name as varchar)) as customer_name,
    trim(cast(segment as varchar)) as segment,
    upper(trim(cast(home_region_id as varchar))) as home_region_id,
    upper(trim(cast(state as varchar))) as state,
    trim(cast(payment_terms as varchar)) as payment_terms,
    cast(onboarded_at as date) as onboarded_on,
    cast(credit_limit_cents as bigint) as credit_limit_cents,
    cast(onboarded_at as timestamp) as updated_at
from {{ ref('customers') }}
