select
    cast(json ->> '$.fetched_at' as timestamp) as fetched_at,
    json ->> '$.repo' as repo,
    json ->> '$.commit_sha' as commit_sha
from {{ source('portfolio', 'meta') }}
