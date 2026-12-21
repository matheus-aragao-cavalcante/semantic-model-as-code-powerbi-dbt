{% macro cents_to_usd(cents_expr) %}
    cast(round(cast({{ cents_expr }} as decimal(18, 2)) / 100.0, 2) as decimal(18, 2))
{% endmacro %}


{% macro safe_divide(numerator, denominator, scale=4) %}
    case
        when {{ denominator }} is null or {{ denominator }} = 0 then cast(null as decimal(12, {{ scale }}))
        else cast(
            round(
                cast({{ numerator }} as decimal(24, 6)) / cast({{ denominator }} as decimal(24, 6)),
                {{ scale }}
            )
            as decimal(12, {{ scale }})
        )
    end
{% endmacro %}


{# Round-half-up integer proration: round(part * amount / whole) in whole cents. #}
{% macro prorate_cents(amount_cents, part, whole) %}
    cast(
        round(
            cast({{ amount_cents }} as decimal(24, 4)) * cast({{ part }} as decimal(24, 4))
            / cast({{ whole }} as decimal(24, 4)),
            0
        )
        as bigint
    )
{% endmacro %}


{% macro date_key(date_expr) %}
    cast(strftime(cast({{ date_expr }} as date), '%Y%m%d') as integer)
{% endmacro %}
