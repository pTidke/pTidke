-- Only a project that is not public yet carries a status, so one day none may. Worth a look, not a failure.
{{ config(severity='warn') }}

{{ portfolio_fields_missing({'projects': ['status']}) }}
