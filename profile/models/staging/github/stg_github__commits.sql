with repos as {{ json_items(
    source('github', 'repos'), 'json', '$.data.user.repositories.nodes[*]', item='repo'
) }},

commits as {{ json_items(
    'repos', 'repo', '$.defaultBranchRef.target.history.nodes[*]',
    item='commit_json', keep=["repo ->> '$.name' as repo_name"]
) }}

select
    repo_name,
    cast(commit_json ->> '$.committedDate' as timestamp) as committed_at,
    cast(cast(commit_json ->> '$.committedDate' as timestamp) as date) as committed_day
from commits
