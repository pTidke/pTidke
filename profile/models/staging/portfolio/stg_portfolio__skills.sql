with items as {{ json_items(source('portfolio', 'content'), 'json', '$.skills[*]') }}

select
    position,
    item ->> '$.name' as domain,
    item ->> '$.accent' as accent
from items
