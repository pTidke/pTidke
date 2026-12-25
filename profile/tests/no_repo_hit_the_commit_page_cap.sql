-- The ingest reads at most 100 commits per repo. Past that the grid would undercount, so say so.
{{ config(severity='warn') }}

select name, commits_in_window
from {{ ref('stg_github__repos') }}
where commits_in_window > 100
