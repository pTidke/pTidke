# How this profile page is built

The README at the top of this repo is not written by hand. It is the output of
a small data pipeline that runs every day: it pulls raw data, shapes it with
dbt, tests it, draws the page from the result, and only then publishes.

```
ingest  →  bronze  →  dbt build (staging → marts, tests)  →  render  →  publish
```

## The stages

| Stage | What it does | Code | Output |
|---|---|---|---|
| Ingest | Reads the contribution calendar and public repos from GitHub's GraphQL API, and the content file of the [portfolio site](https://github.com/pTidke/portfolio-pnt). | [`ingest_github.py`](ingest_github.py), [`ingest_portfolio.py`](ingest_portfolio.py) | [`data/bronze/`](../data/bronze): the raw JSON, exactly as it arrived |
| Transform | dbt on DuckDB. Staging models pick the JSON apart into typed rows; marts hold exactly what the page shows. | [`profile/models/`](../profile/models), [`transform.py`](transform.py) | [`data/silver/`](../data/silver) and [`data/gold/`](../data/gold) as CSV |
| Test | Runs inside `dbt build`: not-null, unique, accepted-values and relationship tests, an enforced contract on every mart, a freshness check on the sources, and a shape check on the portfolio data. | [`_staging.yml`](../profile/models/staging/_staging.yml), [`_marts.yml`](../profile/models/marts/_marts.yml), [`profile/tests/`](../profile/tests) | pass, or the run stops here |
| Snake | The contribution snake is drawn by [Platane/snk](https://github.com/Platane/snk) in the workflow, then recoloured to the page's palette and framed. | [`snake.py`](snake.py) | `assets/snake.svg` |
| Render | Draws every pane as an SVG from the gold tables and dbt's own run results, and writes `README.md`. | [`render/`](render) | [`assets/`](../assets), [`README.md`](../README.md) |
| Publish | Moves the new page into place only if everything above passed, and adds a row to the run history. | [`run.py`](run.py) | [`data/gold/run_history.csv`](../data/gold/run_history.csv) |

The README is declared as a dbt exposure
([`exposures.yml`](../profile/models/exposures.yml)), which is why it sits at
the end of the lineage drawn on the page. That drawing is made from dbt's
manifest, so it always shows the real graph.

## What can go wrong, and what happens

- **The portfolio renames or drops a field the page needs.** A `not_null` test
  on the staging model fails and the run stops with the model and column in the
  message.
- **The GitHub API fails or rate-limits.** Bronze files are written all
  together or not at all; the run stops.
- **The data is stale.** A test fails if either source was fetched more than 26
  hours before the run.
- **Only the snake fails.** The snake is decoration: the page is published with
  the snake that was already there.

In every failing case nothing is committed, the workflow turns red, and the
page keeps showing the last good run with that run's date in its status bar.

## Things worth knowing

- **Only my own commits count.** The activity grid asks GitHub for commits I
  authored on each default branch, so the pipeline's daily bot commit never
  shows up as activity.
- **Text is drawn as outlines.** GitHub shows an SVG as an image, and an image
  cannot load fonts. The renderer shapes text with HarfBuzz and writes each
  glyph as a path, so every device shows the same letters and nothing is
  fetched. The two fonts, IBM Plex Sans and JetBrains Mono, are in
  [`fonts/`](fonts) with their licences (SIL Open Font License).
- **One file, two themes.** Each SVG carries dark and light colours and picks
  one with `prefers-color-scheme`, which follows the browser or system setting.
- **Motion is small and optional.** Records move along the lineage, a dot
  pulses, the snake eats. All of it stops for visitors who ask for reduced
  motion.
- **Same inputs, same bytes.** The run takes its time from one `now` value and
  never reads the clock again, so a rebuild from the same bronze files gives an
  identical page.
- **No secrets.** The workflow uses only its built-in token and reads public
  data.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and Node.

```bash
uv sync
```

Rebuild the page from the bronze files in the repo. `--now` has to be within 26
hours of when they were fetched, or the freshness test stops the run:

```bash
uv run python -m pipeline.run --offline data/bronze --now "$(jq -r .fetched_at data/bronze/github/_meta.json)"
```

A live run, with a token that can read public data:

```bash
GITHUB_TOKEN=$(gh auth token) uv run python -m pipeline.run
```

The tests:

```bash
uv run pytest
```

## Layout

```
README.md                  generated
assets/                    generated SVG panes and buttons
data/bronze|silver|gold/   generated data, one snapshot; git history is the history
profile/                   the dbt project: sources, staging, marts, tests, exposure
pipeline/                  ingest, transform, snake, renderer, fonts
tests/                     pytest suite and recorded fixtures
.github/workflows/         the daily workflow
```
