select
    cast(json ->> '$.fetched_at' as timestamp) as fetched_at,
    json ->> '$.login' as login,
    cast(json ->> '$.window_days' as integer) as window_days
from {{ source('github', 'meta') }}
