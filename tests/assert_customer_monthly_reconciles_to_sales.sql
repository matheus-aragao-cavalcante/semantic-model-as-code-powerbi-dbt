-- Invariant: the customer-month mart carries exactly the net sales and margin of the fact, month by month.
with fact as (
    select
        cast(date_trunc('month', invoice_date) as date) as month_start,
        sum(net_amount) as net_amount,
        sum(gross_margin_amount) as gross_margin_amount
    from {{ ref('fct_sales') }}
    group by 1
),

mart as (
    select
        month_start,
        sum(net_amount) as net_amount,
        sum(gross_margin_amount) as gross_margin_amount
    from {{ ref('mart_customer_monthly') }}
    group by 1
)

select fact.month_start
from fact
full outer join mart on fact.month_start = mart.month_start
where mart.month_start is null
   or fact.month_start is null
   or abs(fact.net_amount - mart.net_amount) > 0.005
   or abs(fact.gross_margin_amount - mart.gross_margin_amount) > 0.005
