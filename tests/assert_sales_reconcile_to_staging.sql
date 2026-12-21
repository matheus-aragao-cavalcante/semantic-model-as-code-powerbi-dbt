-- Invariant: the fact ties back to the staged lines and returns (cents, whole dataset).
with fact as (
    select
        sum(gross_amount) as gross,
        sum(discount_amount) as discounts,
        sum(return_amount) as returns
    from {{ ref('fct_sales') }}
),

staged as (
    select
        sum(cast(quantity as bigint) * unit_price_cents) / 100.0 as gross
    from {{ ref('stg_thornvale__invoice_lines') }}
),

credited as (
    select sum(return_credit_cents) / 100.0 as returns from {{ ref('int_returns_by_line') }}
)

select 1
from fact, staged, credited
where abs(fact.gross - staged.gross) > 0.005
   or abs(fact.returns - credited.returns) > 0.005
