-- Customer x region x month. New / reactivated flags come from the customer-level purchase history.
with monthly as (
    select
        customer_key,
        region_key,
        cast(date_trunc('month', invoice_date) as date) as month_start,
        count(distinct invoice_id) as invoices,
        sum(quantity) as units,
        sum(net_amount) as net_amount,
        sum(return_amount) as return_amount,
        sum(gross_margin_amount) as gross_margin_amount
    from {{ ref('fct_sales') }}
    group by 1, 2, 3
),

customer_months as (
    select distinct customer_key, month_start from monthly
),

history as (
    select
        customer_key,
        month_start,
        lag(month_start) over (partition by customer_key order by month_start) as prior_month_start,
        row_number() over (partition by customer_key order by month_start) as purchase_month_number
    from customer_months
),

flagged as (
    select
        history.customer_key,
        history.month_start,
        (history.purchase_month_number = 1 and customers.onboarded_on >= cast('{{ var("reporting_start_date") }}' as date)) as is_first_purchase_month,
        cast(date_diff('month', history.prior_month_start, history.month_start) as integer) as months_since_prior_purchase,
        coalesce(date_diff('month', history.prior_month_start, history.month_start) >= {{ var('reactivation_gap_months') }}, false) as is_reactivation
    from history
    inner join {{ ref('dim_customer') }} as customers on history.customer_key = customers.customer_key
)

select
    monthly.customer_key,
    monthly.region_key,
    monthly.month_start,
    {{ date_key('monthly.month_start') }} as month_start_key,
    cast(monthly.invoices as integer) as invoices,
    cast(monthly.units as integer) as units,
    cast(monthly.net_amount as decimal(18, 2)) as net_amount,
    cast(monthly.return_amount as decimal(18, 2)) as return_amount,
    cast(monthly.gross_margin_amount as decimal(18, 2)) as gross_margin_amount,
    flagged.is_first_purchase_month,
    flagged.is_reactivation,
    flagged.months_since_prior_purchase
from monthly
inner join flagged
    on monthly.customer_key = flagged.customer_key
    and monthly.month_start = flagged.month_start
