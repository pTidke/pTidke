{#
  One row for every field that no item of its list in the portfolio's content
  file carries any more.

  A not_null test only sees rows that exist. A field that only some items have
  (a project's links, a role's client) can be renamed in lib/data.ts and every
  such test still passes, on a page that has quietly lost that content. This
  looks at the keys themselves.

  fields: {'projects': ['metrics', 'links'], 'experience': ['client']}
#}
{% macro portfolio_fields_missing(fields) %}
with content as (
    select json from {{ source('portfolio', 'content') }}
),

items as (
    {% for list in fields %}
    select '{{ list }}' as list, unnest(json_extract(json, '$.{{ list }}[*]')) as item from content
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

keys as (
    select list, unnest(json_keys(item)) as field from items
),

expected as (
    {% for list, names in fields.items() %}
    {% set outer = loop %}
    {% for name in names %}
    select '{{ list }}' as list, '{{ name }}' as field
    {% if not (outer.last and loop.last) %}union all{% endif %}
    {% endfor %}
    {% endfor %}
)

select
    expected.list || '.' || expected.field as field,
    'no item carries this field any more: renamed or removed in lib/data.ts?' as problem
from expected
where not exists (
    select 1 from keys where keys.list = expected.list and keys.field = expected.field
)
order by 1
{% endmacro %}
