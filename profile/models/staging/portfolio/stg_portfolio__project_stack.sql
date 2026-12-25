with projects as {{ json_items(
    source('portfolio', 'content'), 'json', '$.projects[*]', item='project'
) }},

items as {{ json_items('projects', 'project', '$.stack[*]', keep=['position as project_position']) }}

select
    project_position,
    position,
    item ->> '$' as tool
from items
