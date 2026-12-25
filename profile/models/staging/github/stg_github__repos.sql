with repos as {{ json_items(source('github', 'repos'), 'json', '$.data.user.repositories.nodes[*]') }}

select
    item ->> '$.name' as name,
    item ->> '$.url' as url,
    coalesce(cast(item ->> '$.isFork' as boolean), false) as is_fork,
    coalesce(cast(item ->> '$.isArchived' as boolean), false) as is_archived,
    cast(item ->> '$.pushedAt' as timestamp) as pushed_at,
    item ->> '$.primaryLanguage.name' as primary_language,
    cast(item ->> '$.defaultBranchRef.target.committedDate' as timestamp) as last_commit_at,
    -- the owner's own commits on the default branch inside the window; 0 when there is no default branch
    coalesce(cast(item ->> '$.defaultBranchRef.target.history.totalCount' as integer), 0) as commits_in_window
from repos
