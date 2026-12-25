with items as {{ json_items(source('portfolio', 'content'), 'json', '$.projects[*]') }}

select
    position,
    item ->> '$.file' as file,
    item ->> '$.name' as name,
    item ->> '$.approach' as approach,
    item ->> '$.status' as status
from items
