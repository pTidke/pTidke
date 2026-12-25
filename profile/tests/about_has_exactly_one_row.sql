select count(*) as about_rows, (select count(*) from {{ ref('mart_activity_summary') }}) as summary_rows
from {{ ref('mart_about') }}
having count(*) != 1 or (select count(*) from {{ ref('mart_activity_summary') }}) != 1
