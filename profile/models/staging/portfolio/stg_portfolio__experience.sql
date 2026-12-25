with items as {{ json_items(source('portfolio', 'content'), 'json', '$.experience[*]') }}

select
    position,
    item ->> '$.file' as file,
    item ->> '$.role' as role,
    item ->> '$.company' as company,
    item ->> '$.client' as client,
    item ->> '$.span' as span,
    item ->> '$.tenure' as tenure,
    item ->> '$.highlight.value' as highlight_value,
    item ->> '$.highlight.label' as highlight_label
from items
