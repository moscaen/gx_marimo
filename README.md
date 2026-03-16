# gx-marimo

An interactive [marimo](https://marimo.io) notebook that demonstrates the **Great Expectations 1.x** data quality workflow end-to-end, using **BigQuery** as the data source.

## What it does

The notebook walks through the full GX 1.x validation pipeline step by step:

1. **Data Context** — creates an ephemeral (in-memory) GX context
2. **Connect to Data** — connects to BigQuery via SQLAlchemy, defines a query asset scoped to the last full clock-hour, and fetches a batch
3. **Define Expectations** — declares data quality rules (e.g. `slotType` must be a known enum value, `pageUrl` must not be null)
4. **Ad-hoc validation** — validates a single expectation against the batch for quick debugging
5. **Expectation Suite** — groups expectations into a named, reusable suite
6. **Validation Definition + Run** — binds the batch definition and suite together, then runs the full validation
7. **Display Results** — renders a summary callout, a full results table, a failures-only table, and stat cards

## Requirements

- Python 3.11+
- A Google Cloud project with BigQuery access
- Application Default Credentials (`gcloud auth application-default login`)
- A `.env` file with the following variables:

```env
GOOGLE_CLOUD_PROJECT=your-project-id
BQ_DATASET=your_dataset
TABLE_NAME=your_table
PARTITION_COLUMN=your_datetime_column
```

## Usage

```bash
uv run marimo run gx_setup.py   # run as a read-only app
uv run marimo edit gx_setup.py  # open in the interactive editor
```

## Dependencies

| Package | Purpose |
| --- | --- |
| `marimo` | Reactive notebook runtime |
| `great-expectations` | Data quality validation framework |
| `sqlalchemy-bigquery` | BigQuery dialect for SQLAlchemy |
| `google-cloud-bigquery-storage` | Fast BigQuery reads via Storage API |
| `python-dotenv` | Load `.env` configuration |
