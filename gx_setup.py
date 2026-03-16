import marimo

__generated_with = "0.20.4"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import great_expectations as gx
    from dotenv import load_dotenv, find_dotenv
    import os
    load_dotenv(find_dotenv(usecwd=True))

    print(gx.__version__)
    return gx, load_dotenv, mo, os


@app.cell
def _(mo):
    mo.md(r"""
    # Great Expectations 1.x — Walkthrough

    This notebook demonstrates the **Great Expectations 1.15.0** workflow end-to-end,
    from connecting to a data source all the way to displaying a validation report.

    ## Core concepts

    | Concept | What it is |
    |---|---|
    | **Data Context** | The entry point. Manages all GX objects (sources, suites, definitions). |
    | **Data Source** | The connection to your database / storage backend (here: BigQuery via SQLAlchemy). |
    | **Data Asset** | A named, queryable slice of data within a source (here: an hourly SQL query). |
    | **Batch Definition** | Describes *which* rows to pull from the asset (here: the whole query result). |
    | **Batch** | The actual data fetched for a single validation run. |
    | **Expectation** | A single data-quality rule (e.g. "column X must not be null"). |
    | **Expectation Suite** | A named collection of expectations applied together. |
    | **Validation Definition** | Links a batch definition to a suite so GX knows *what data* to test with *which rules*. |
    | **Validation Results** | The outcome: pass/fail for every expectation in the suite. |

    ### Workflow
    ```
    Data Context
    └── Data Source  →  Data Asset  →  Batch Definition  →  Batch
                                                                │
    Expectation Suite (list of Expectations) ───────────────────┤
                                                                ▼
                                        Validation Definition  →  Results
    ```
    """)
    return


@app.cell
def _():
    # ---------------------------------------------------------------------------
    # Helper utilities
    # ---------------------------------------------------------------------------

    def get_default_time_range() -> tuple[str, str]:
        """Returns (start_time, end_time) covering the last full clock-hour.

        Example: if now is 14:37, returns ("2025-01-01 13:00:00", "2025-01-01 14:00:00").
        Using a full, closed hour avoids partial-hour data that could skew quality checks.
        """
        from datetime import datetime, timedelta

        # Truncate to the hour boundary (drop minutes/seconds)
        now = datetime.now().replace(minute=0, second=0, microsecond=0)
        end_time = now.strftime("%Y-%m-%d %H:%M:%S")
        start_time = (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        return start_time, end_time

    def parse_validation_results(results):
        """Flatten GX ValidationResults into a list of dicts for easy table display.

        Each dict has: Column, Expectation type, Passed (emoji), Failing eventIds,
        and raw Details.  The eventIds are populated when result_format="COMPLETE"
        and unexpected_index_column_names=["eventId"] is passed to .run().
        """
        rows = []
        for result in results.results:
            # unexpected_index_list is a list of dicts like {"eventId": "abc-123"},
            # one per failing row.  Falls back to [] when not requested.
            failing_ids = [
                entry.get("eventId")
                for entry in result.result.get("unexpected_index_list", [])
            ]
            rows.append({
                "Column": result.expectation_config.kwargs.get("column", "N/A"),
                "Expectation": result.expectation_config.type,
                "Passed": "✅" if result.success else "❌",
                "Failing eventIds": failing_ids if failing_ids else "—",
                "Details": str(result.result),
            })
        return rows

    return get_default_time_range, parse_validation_results


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 1 — Create the Data Context

    `gx.get_context()` returns an **ephemeral** (in-memory) context by default.
    No files are written to disk unless you pass `mode="file"` or `mode="cloud"`.

    The context is the single object through which you access every other GX resource.
    """)
    return


@app.cell
def _(get_default_time_range, gx, load_dotenv, os):
    # ---------------------------------------------------------------------------
    # Step 1: Data Context
    # ---------------------------------------------------------------------------
    # gx.get_context() creates an ephemeral (in-memory) context.
    # Use mode="file" to persist configuration to disk, or mode="cloud" for GX Cloud.
    context = gx.get_context()


    # ---------------------------------------------------------------------------
    # Configuration — edit these variables to point at your own table
    # ---------------------------------------------------------------------------

    load_dotenv()
    GOOGLE_CLOUD_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT")
    BQ_DATASET = os.environ.get("BQ_DATASET")
    TABLE_NAME = os.environ.get("TABLE_NAME")
    PARTITION_COLUMN = os.environ.get("PARTITION_COLUMN")   # column used to filter rows by time
    TABLE_PATH = f"{GOOGLE_CLOUD_PROJECT}.{BQ_DATASET}.{TABLE_NAME}"
    COLUMNS_TO_CHECK = ["slotType", "pageUrl"]  # columns that will be validated

    # SQLAlchemy connection string for BigQuery
    # The trailing "?" allows appending query-string options if needed
    connection_string = f"bigquery://{GOOGLE_CLOUD_PROJECT}/{BQ_DATASET}?"

    # Build a WHERE clause that selects exactly one hour of data
    start_time, end_time = get_default_time_range()
    time_slice = (
        f"WHERE {PARTITION_COLUMN} >= DATETIME('{start_time}') "
        f"AND {PARTITION_COLUMN} < DATETIME('{end_time}')"
    )
    return (
        COLUMNS_TO_CHECK,
        TABLE_NAME,
        TABLE_PATH,
        connection_string,
        context,
        time_slice,
    )


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 2 — Connect to Data

    GX uses a three-level hierarchy to describe your data:

    1. **Data Source** — the database connection (BigQuery, Postgres, Snowflake, …).
    2. **Data Asset** — a named SQL query or table within that source.
       Here we use a *query asset* so we can push the time filter down to BigQuery
       and avoid scanning the whole table.
    3. **Batch Definition** — tells GX how to split the asset into batches.
       `add_batch_definition_whole_table` treats the entire query result as one batch,
       which is fine because the SQL already limits the window to one hour.

    `add_or_update_*` methods are idempotent: safe to re-run without creating duplicates.
    """)
    return


@app.cell
def _(
    COLUMNS_TO_CHECK,
    TABLE_NAME,
    TABLE_PATH,
    connection_string,
    context,
    time_slice,
):
    # ---------------------------------------------------------------------------
    # Step 2: Connect to Data
    # ---------------------------------------------------------------------------

    # 2a. Data Source — registers the BigQuery connection with the context.
    #     add_or_update_sql is idempotent: calling it again with the same name
    #     updates the connection string instead of raising an error.
    data_source = context.data_sources.add_or_update_sql(
        "bigquery", connection_string=connection_string
    )

    # 2b. Data Asset — a SQL query that selects only the columns we care about
    #     for the last full hour.  Filtering here keeps the batch small and fast.
    query = f"""
        SELECT eventId, {", ".join(COLUMNS_TO_CHECK)}
        FROM `{TABLE_PATH}`
        {time_slice}
    """
    query_asset = data_source.add_query_asset(
        name=f"{TABLE_NAME}_hourly", query=query
    )

    # 2c. Batch Definition — "whole table" means: use all rows returned by the query
    #     as a single batch (no further splitting by date/partition key needed).
    batch_definition = query_asset.add_batch_definition_whole_table(name=TABLE_NAME)

    # 2d. Batch — fetches the actual data for this run.
    #     You can also call batch_definition.get_batch(batch_parameters={...})
    #     to pass dynamic parameters (e.g. a specific date).
    batch = batch_definition.get_batch()
    return batch, batch_definition


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 3 — Define Expectations

    An **Expectation** is a single, self-contained data-quality rule.
    GX ships with 50+ built-in expectation types; you can also write custom ones.

    Common expectations:
    - `ExpectColumnValuesToNotBeNull` — no nulls allowed in a column.
    - `ExpectColumnValuesToBeInSet` — every **row** value must appear in a whitelist *(row-level)*.
    - `ExpectColumnDistinctValuesToBeInSet` — the **set of distinct values** must be a subset of a whitelist *(aggregate-level — cannot pinpoint failing rows)*.
    - `ExpectColumnValuesToBeBetween` — values must fall within a numeric range.
    - `ExpectTableRowCountToBeBetween` — row count must be within bounds.

    > **Row-level vs aggregate expectations**
    >
    > Row-level expectations (e.g. `ExpectColumnValuesToBeInSet`) evaluate each row
    > individually. GX can therefore report *which* rows failed, identified by an index
    > column such as `eventId`.
    >
    > Aggregate expectations (e.g. `ExpectColumnDistinctValuesToBeInSet`) summarise the
    > whole column first and only then check the rule. There is no concept of a "failing
    > row" — only a failing summary statistic.

    Expectations are plain Python objects — you can create them once and reuse them
    across multiple suites or validation runs.
    """)
    return


@app.cell
def _(COLUMNS_TO_CHECK, gx):
    # ---------------------------------------------------------------------------
    # Step 3: Define Expectations
    # ---------------------------------------------------------------------------

    # Rule 1: every slotType value in every row must be one of the known enum values.
    # We use ExpectColumnValuesToBeInSet (row-level) rather than
    # ExpectColumnDistinctValuesToBeInSet (aggregate) so that GX can report the
    # exact eventIds of rows with an invalid slotType via unexpected_index_list.
    expectation_slotType_has_valid_values = (
        gx.expectations.ExpectColumnValuesToBeInSet(
            column=COLUMNS_TO_CHECK[0],
            value_set=[
                "basket",
                "brand",
            ],
        )
    )

    # Rule 2: pageUrl must never be null — every basket-load event must have a URL.
    expectation_pageUrl_is_not_null = (
        gx.expectations.ExpectColumnValuesToNotBeNull(column=COLUMNS_TO_CHECK[1])
    )

    # Collect all expectations into a list to add to the suite later
    expectations = [
        expectation_pageUrl_is_not_null,
        expectation_slotType_has_valid_values,
    ]
    return expectation_slotType_has_valid_values, expectations


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 4 (optional) — Validate a Single Expectation Against a Batch

    Before building a full suite you can validate a single expectation directly
    against a batch.  This is handy for quick ad-hoc checks during development.

    `batch.validate(expectation)` returns a `ExpectationValidationResult` with:
    - `success` — True / False
    - `result` — observed statistics (e.g. unexpected value count, sample rows)
    - `expectation_config` — the original expectation that was evaluated
    """)
    return


@app.cell
def _(batch, expectation_slotType_has_valid_values):
    # ---------------------------------------------------------------------------
    # Step 4: Ad-hoc single-expectation validation
    # ---------------------------------------------------------------------------
    # Useful for debugging a specific rule without running the whole suite.
    # The result object contains detailed observed statistics.
    validation_result = batch.validate(
        expectation_slotType_has_valid_values,
        result_format={
            "result_format": "COMPLETE",
            "unexpected_index_column_names": ["eventId"],
        },
    )
    return (validation_result,)


@app.cell
def _(validation_result):
    # Print the raw result dict so you can inspect observed values, unexpected
    # counts, partial_unexpected_list, etc.
    print(validation_result)
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 5 — Create an Expectation Suite

    An **Expectation Suite** is a named, reusable collection of expectations.
    Grouping expectations into a suite lets you:
    - Version-control your data quality rules as a unit.
    - Attach the same suite to multiple batch definitions (different tables or time windows).
    - View aggregate pass/fail history in GX Cloud.

    `context.suites.add_or_update(suite)` persists the suite to the context store
    (in-memory here; to disk / Cloud in other modes).
    """)
    return


@app.cell
def _(TABLE_NAME, context, expectations, gx):
    # ---------------------------------------------------------------------------
    # Step 5: Expectation Suite
    # ---------------------------------------------------------------------------

    suite_name = f"{TABLE_NAME}_suite"

    # Create an empty suite object (just a name + metadata container at this point)
    suite = gx.ExpectationSuite(name=suite_name)

    # Persist / update the suite in the context so it can be referenced later.
    # If a suite with this name already exists it will be overwritten.
    suite = context.suites.add_or_update(suite)

    # Add each expectation to the suite one by one.
    # Alternatively, you could pass expectations= to ExpectationSuite() directly.
    for expectation in expectations:
        suite.add_expectation(expectation)
    return suite, suite_name


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 6 — Create a Validation Definition and Run It

    A **Validation Definition** is the glue that binds:
    - **What data** to validate (a Batch Definition)
    - **Which rules** to apply (an Expectation Suite)

    Calling `.run()` fetches a fresh batch and evaluates every expectation in the suite.
    The returned `ValidationResults` object contains one `ExpectationValidationResult`
    per expectation, plus aggregate success/failure counts.

    > **Note:** In GX 1.x, `ValidationDefinition` replaces the older `Checkpoint` API.
    > Checkpoints still exist but are now an optional orchestration layer on top of
    > one or more Validation Definitions.
    """)
    return


@app.cell
def _(TABLE_NAME, batch_definition, context, gx, suite):
    # ---------------------------------------------------------------------------
    # Step 6: Validation Definition + Run
    # ---------------------------------------------------------------------------

    definition_name = f"{TABLE_NAME}__definition"

    # Bind the batch definition (data) and the suite (rules) together.
    validation_definition = gx.ValidationDefinition(
        data=batch_definition,
        suite=suite,
        name=definition_name,
    )

    # Persist to the context (idempotent — safe to re-run).
    validation_definition = context.validation_definitions.add_or_update(
        validation_definition
    )

    # Execute: fetches the batch and evaluates all expectations in the suite.
    # Returns a ValidationResults object (iterable over ExpectationValidationResult).
    validation_results = validation_definition.run(
        result_format={
            "result_format": "COMPLETE",
            "unexpected_index_column_names": ["eventId"],
        }
    )
    return (validation_results,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Step 7 — Display Results
    """)
    return


@app.cell
def _(mo, parse_validation_results, suite_name, validation_results):
    # ---------------------------------------------------------------------------
    # Step 7: Parse and summarise results
    # ---------------------------------------------------------------------------

    # Flatten the results into plain dicts for the marimo table widget
    rows = parse_validation_results(validation_results)

    total = len(rows)
    passed = sum(1 for r in rows if r["Passed"] == "✅")
    failures = [r for r in rows if r["Passed"] == "❌"]
    failed = total - passed

    # Callout banner — green if all checks passed, red if any failed
    summary = mo.callout(
        mo.md(
            f"**Suite: `{suite_name}`** — {passed}/{total} checks passed | {failed} failed"
        ),
        kind="success" if failed == 0 else "danger",
    )
    return failed, failures, passed, rows, summary, total


@app.cell
def _(failures, mo, rows, summary):
    # ---------------------------------------------------------------------------
    # Render the full results table + a failures-only table (if any)
    # ---------------------------------------------------------------------------
    mo.vstack([
        summary,
        mo.md("### All Results"),
        mo.ui.table(rows),
        mo.md("### Failures Only") if failures else mo.md(""),
        mo.ui.table(failures) if failures else mo.md(""),
    ])
    return


@app.cell
def _(failed, mo, passed, total):
    # ---------------------------------------------------------------------------
    # Stat cards — quick numeric summary at a glance
    # ---------------------------------------------------------------------------
    mo.hstack([
        mo.stat(label="Total Checks", value=str(total)),
        mo.stat(label="Passed", value=str(passed)),
        mo.stat(label="Failed", value=str(failed)),
    ])
    return


if __name__ == "__main__":
    app.run()
