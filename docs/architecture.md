# Architecture: Accessibility Audit Platform

This document describes how the audit engine works today (v0.1) and how it is designed to scale from a 20-title prototype to continuous, ecosystem-wide measurement. I wrote it the way I would write an internal design doc: current state first, target state second, tradeoffs stated plainly.

## 1. What the system has to do

Four jobs, in dependency order:

1. **Ingest** title metadata and accessibility signals from public sources
2. **Conform** them into a single dimensional model keyed on title x platform
3. **Score** each title-platform pair on caption presence, caption quality risk, audio description presence, and language coverage
4. **Publish** the results as a scorecard (CSV/JSON today, a queryable table and static site at scale)

The hard constraint shaping everything: **public sources only.** A measurement tool is only useful if platforms, researchers, and advocacy groups can all reproduce it. That rules out any privileged data access and makes source-attribution a first-class column, not an afterthought.

## 2. Current state (v0.1)

```
TMDb API ──┐
ADP search ─┼─> accessibility_audit.py ──> scorecard.csv / scorecard.json ──> site/ (static)
manual data ┘
```

A single Python script with three source adapters, a join on normalized platform names, and a summary-stats pass. Honest assessment: this is a proof of the join logic and the scoring shape, not a pipeline. It has no scheduling, no incremental state, no history, and the caption-quality signal for the sample set is manually researched.

What it does prove: the entity resolution problem (TMDb provider names vs. ADP platform names vs. platform marketing names) is tractable with a small normalization layer, and the "no public data found" state is itself a reportable finding, which shapes the data model below.

## 3. Target architecture

```
                    ┌──────────────── Orchestration: Airflow (MWAA) ────────────────┐
                    │                                                                │
  TMDb API ──> raw_tmdb ─┐                                                           │
  ADP directory > raw_adp ─┼─> S3 (raw, partitioned by source/ingest_date)           │
  IMDb datasets > raw_imdb ─┘        │                                               │
  (title.basics, principals)         ▼                                               │
                              Iceberg tables (bronze)                                 │
                                     │  dbt                                           │
                                     ▼                                               │
                              staging models (silver)                                 │
                                     │  dbt + tests                                   │
                                     ▼                                               │
                       dimensional marts (gold): star schema                          │
                                     │                                               │
                    ┌────────────────┼────────────────┐                              │
                    ▼                ▼                ▼                              │
             scorecard export   Whisper NER risk   site JSON                          │
             (Athena/Redshift)  scoring (batch)    (static publish)                   │
```

Layer choices and why:

- **S3 + Apache Iceberg** for storage. Accessibility status changes over time (a platform adds AD to a title) and the history is the product. Iceberg gives schema evolution, time travel, and cheap partition rewrites without running a warehouse 24/7.
- **Airflow (MWAA)** for orchestration. Daily ADP and TMDb refresh, weekly IMDb dataset sync (the TSVs update on that cadence), monthly tokenizer re-scoring when show entity lists change. Nothing here needs streaming; a daily batch SLA is honest for the data's actual rate of change, and choosing Kafka here would be resume-driven engineering.
- **dbt** for transformation. Staging models per source, marts as the star schema in section 4, tests in schema.yml as the quality gate between silver and gold.
- **Athena** for ad hoc queries against Iceberg; Redshift only if concurrent dashboard load ever justifies it. Cost honesty: at 10M titles x ~10 platforms, the fact table is on the order of 10^8 rows, small enough that Athena on Iceberg is likely the permanent answer.
- **Whisper NER risk scoring** runs as a batch job per title: pull the entity list from IMDb principals, tokenize, write risk scores back as a fact attribute. CPU-only, embarrassingly parallel, fits Lambda or a small Batch job.

## 4. Data model

Star schema, one fact at title x platform x observation date grain. See `pipeline/dbt/` for the implemented models.

- `dim_title`: canonical title identity, resolved across TMDb id / IMDb tconst, original language, genres, release year
- `dim_platform`: platform identity with a name-normalization seed (the "Amazon Prime Video" vs "Prime Video" problem lives here, in one place)
- `dim_language`: ISO code, English name, US speaker population (for gap prioritization)
- `fct_accessibility_status`: one row per title-platform-observation, with captions_documented, ad_documented, ad_source, caption_language_list, ner_error_risk, and always a source attribution per signal
- `fct_accessibility_status` is snapshotted with **SCD Type 2** semantics (dbt snapshots): when Netflix adds audio description to a title, we close the old row and open a new one. Coverage-over-time is the single most valuable query this system can answer and it only exists if history is modeled from day one.

Key modeling decision: **UNKNOWN is a value, not a null.** "No public documentation found" is a finding the scorecard reports. Nulls would silently drop it from aggregates.

## 5. Data quality gates

Enforced as dbt tests between staging and marts:

- uniqueness on (title_id, platform_id, observed_at)
- referential integrity from fact to all three dims
- accepted_values on status fields (true / false / UNKNOWN)
- freshness: ADP-sourced rows older than 35 days fail the build (their directory updates monthly)
- row-count anomaly check: a source refresh that drops more than 20% of prior rows halts publish rather than shipping a hole in the scorecard

## 6. Scaling path and cost

| Stage | Titles | Approach | Est. monthly cost |
|---|---|---|---|
| v0.1 (now) | 20 | single script, manual run | $0 |
| v0.2 | ~2,000 | script + GitHub Actions cron, results committed | $0 |
| v1 | ~100k (all titles on major US platforms) | MWAA small + S3/Iceberg + Athena | low hundreds |
| v2 | 10M (full IMDb catalog) | same architecture, larger partitions | still low hundreds; storage-dominated |

The architecture does not change between v1 and v2, only partition sizing. That is deliberate: the design goal was an architecture where scale is a config change, not a rewrite.

## 7. What I would build next, in order

1. Replace manual accessibility data with the scheduled ADP + platform-docs ingestion (v0.2)
2. dbt project with the star schema and tests (implemented, see `pipeline/dbt/`)
3. IMDb datasets integration for entity lists, feeding the NER risk scorer per title
4. dbt snapshots for SCD2 history once there are two or more observation dates
5. Caption form auditor: timing, readability, and AD-gap detection against published style-guide thresholds (implemented, see `prototype/caption_auditor.py`)
6. WER scorer with separate named-entity error rate, the before/after benchmark for entity-grounded correction (implemented, see `prototype/wer_comparator.py`)
7. End-to-end caption accuracy study (real audio through production ASR, scored with the WER comparator above) to replace the tokenizer proxy with direct measurement
