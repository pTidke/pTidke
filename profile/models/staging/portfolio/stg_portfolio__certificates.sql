with items as {{ json_items(source('portfolio', 'content'), 'json', '$.certificates[*]') }}

select
    position,
    item ->> '$.title' as title,
    item ->> '$.issuer' as issuer,
    item ->> '$.span' as span,
    item ->> '$.href' as href
from items
