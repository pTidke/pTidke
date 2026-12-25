with items as {{ json_items(source('portfolio', 'content'), 'json', '$.headlines[*]') }}

select
    position,
    item ->> '$.value' as value,
    item ->> '$.label' as label
from items
