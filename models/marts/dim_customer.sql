select
    cast(row_number() over (order by customers.customer_id) as integer) as customer_key,
    customers.customer_id,
    customers.customer_name,
    customers.segment,
    regions.region_name as home_region_name,
    customers.state,
    customers.payment_terms,
    customers.onboarded_on,
    {{ cents_to_usd('customers.credit_limit_cents') }} as credit_limit_usd
from {{ ref('stg_thornvale__customers') }} as customers
inner join {{ ref('stg_thornvale__regions') }} as regions on customers.home_region_id = regions.region_id
