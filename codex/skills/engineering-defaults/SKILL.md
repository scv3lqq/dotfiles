---
name: engineering-defaults
description: Apply personal defaults for Go, Python, data engineering and architecture diagrams.
---

# Engineering defaults

Use the relevant section for choices the project and user have left open.
Preserve existing dependencies and layouts in established projects.

## Go services and CLI tools

Prefer Go for new standalone services and CLI tools. Start with `cmd/` and
`internal/{domain,usecase,handler,repository,app}/` as needed. Keep dependencies
pointing inward and avoid mutable global state. Reserve `pkg/` for public
packages and `api/` for contracts.
Use zerolog, table-driven tests and golangci-lint v2. Wrap errors with
`fmt.Errorf("operation: %w", err)`. For PostgreSQL use pgx v5, sqlc and goose.
Avoid gorm, ent, slog and direct database/sql in new projects.

## Python

Prefer Python 3.11+, uv, Ruff for lint and formatting, type hints and strict mypy.
Use dataclasses or Pydantic v2 for structured input. Avoid unexplained `Any`,
untyped lambdas and mutable module state. Outside a uv project use `uvx ruff`
and `uvx mypy`.

## Data pipelines

Prefer Iceberg V2, Spark SQL before PySpark and dbt for Impala. Above one
million rows use Spark or Polars instead of pandas. Use Airflow TaskFlow
and sensors or deferrable operators for waiting.
Specify retry and quota handling for S3, and delivery semantics for Kafka.

## Architecture and data flow diagrams

For architecture, component and data flow diagrams, including ExcaliDash and
Excalidraw, use a white landscape canvas. Show only real components, flowing
left to right from actors through services to workers, stores and outputs.
Use rounded rectangles for services and cylinders for streams (horizontal)
and stores (upright). Label pool and subsystem boundaries.
Use restrained pastel fills by role and short dark names, optionally with
the role or technology below. Route thin, mostly
orthogonal arrows around boxes and text. Label edges with actions or messages,
distinguishing commands, replies and data where relevant.
