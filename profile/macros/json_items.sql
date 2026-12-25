{#
  One row per element of a JSON array, with its 1-based position.

  Bronze is read as raw JSON and picked apart by path, never by inferred
  structure, so an empty list or a missing key gives zero rows or a NULL
  instead of changing a column's type.
#}
{% macro json_items(relation, json_column, path, item='item', keep=[]) %}
(
    select
        {%- for column in keep %}
        {{ column }},
        {%- endfor %}
        unnest(json_extract({{ json_column }}, '{{ path }}')) as {{ item }},
        cast(generate_subscripts(json_extract({{ json_column }}, '{{ path }}'), 1) as integer) as position
    from {{ relation }}
)
{% endmacro %}
