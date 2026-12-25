with items as {{ json_items(source('portfolio', 'content'), 'json', '$.readme.glance[*]') }}

select
    position,
    item ->> '$[0]' as key,
    item ->> '$[1]' as value
from items
