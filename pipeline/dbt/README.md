# dbt project: accessibility audit marts

Dimensional model for the accessibility scorecard. Star schema:
`dim_title`, `dim_platform`, `dim_language`, `fct_accessibility_status`
at title x platform x observation grain, with SCD Type 2 history via
dbt snapshots.

Design notes and the full architecture are in `../../docs/architecture.md`.
Status: models and tests are written against the target source layout
described there; the v0.1 prototype still runs as a single script, and
this project is the shape it grows into at v1.
