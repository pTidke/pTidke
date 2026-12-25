{% test at_least_one_row(model) %}
select 1 as missing where (select count(*) from {{ model }}) = 0
{% endtest %}
