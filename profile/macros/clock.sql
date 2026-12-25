{% macro now_ts() %}cast('{{ var("now") }}' as timestamp){% endmacro %}

{% macro today() %}cast({{ now_ts() }} as date){% endmacro %}

{# First day of the 28-day activity window that ends today. #}
{% macro window_start() %}({{ today() }} - 27){% endmacro %}
