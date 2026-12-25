with items as {{ json_items(source('portfolio', 'content'), 'json', '$.education[*]') }}

select
    position,
    item ->> '$.school' as school,
    item ->> '$.degree' as degree,
    item ->> '$.span' as span
from items
