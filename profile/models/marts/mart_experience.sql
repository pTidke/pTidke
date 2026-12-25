select
    position,
    file,
    role,
    company || coalesce(' · client: ' || client, '') as employer,
    span,
    tenure,
    highlight_value,
    highlight_label
from {{ ref('stg_portfolio__experience') }}
