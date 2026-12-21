-- Return credits prorated from the invoiced value of the original line (net of its discount),
-- plus restocked and replacement quantities valued at standard cost.
with returns as (
    select
        line_id,
        sum(returned_quantity) as returned_quantity,
        sum(replacement_quantity) as replacement_quantity,
        sum(case when is_restockable then returned_quantity else 0 end) as restocked_quantity,
        count(*) as return_events
    from {{ ref('stg_thornvale__returns') }}
    group by line_id
)

select
    lines.line_id,
    returns.returned_quantity,
    returns.replacement_quantity,
    returns.restocked_quantity,
    returns.return_events,
    {{ prorate_cents('lines.invoiced_cents', 'returns.returned_quantity', 'lines.quantity') }} as return_credit_cents,
    returns.replacement_quantity * lines.standard_cost_cents as replacement_cost_cents,
    returns.restocked_quantity * lines.standard_cost_cents as restocked_cost_cents
from returns
inner join {{ ref('int_invoice_lines_priced') }} as lines on returns.line_id = lines.line_id
