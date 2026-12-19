import boto3
import pandas as pd
import time
import os


AWS_REGION = "ap-south-1"
DATABASE = "policyflow"


def execute_query(query, bucket_name=None):

    bucket_name = bucket_name or os.getenv(
        "POLICYFLOW_BUCKET"
    )

    if not bucket_name:
        raise ValueError("S3 bucket name is not configured")

    athena = boto3.client(
        "athena",
        region_name=AWS_REGION
    )

    # Submit SQL query
    response = athena.start_query_execution(
        QueryString=query,
        QueryExecutionContext={
            "Database": DATABASE
        },
        ResultConfiguration={
            "OutputLocation":
                f"s3://{bucket_name}/athena-results/"
        }
    )

    query_id = response["QueryExecutionId"]

    # Wait for query completion
    start_time = time.monotonic()

    while True:

        response = athena.get_query_execution(
            QueryExecutionId=query_id
        )

        status = response["QueryExecution"]["Status"]

        state = status["State"]

        if state == "SUCCEEDED":
            break

        if state in ["FAILED", "CANCELLED"]:

            reason = status.get(
                "StateChangeReason",
                "Unknown error"
            )

            raise RuntimeError(
                f"Athena query {state}: {reason}"
            )

        if time.monotonic() - start_time > 120:

            athena.stop_query_execution(
                QueryExecutionId=query_id
            )

            raise TimeoutError("Athena query timed out")

        time.sleep(1)

    # Retrieve all query results
    paginator = athena.get_paginator(
        "get_query_results"
    )

    rows = []
    columns = []
    first_page = True

    for page in paginator.paginate(
        QueryExecutionId=query_id
    ):

        result_set = page["ResultSet"]

        page_rows = result_set["Rows"]

        if first_page:

            columns = [
                column["Name"]
                for column in result_set[
                    "ResultSetMetadata"
                ]["ColumnInfo"]
            ]

            # Skip the column header row
            page_rows = page_rows[1:]

            first_page = False

        for row in page_rows:

            values = [
                cell.get("VarCharValue")
                for cell in row["Data"]
            ]

            values += [None] * (
                len(columns) - len(values)
            )

            rows.append(values)

    return pd.DataFrame(
        rows,
        columns=columns
    )