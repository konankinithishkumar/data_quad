CREATE DATABASE IF NOT EXISTS policyflow;
CREATE EXTERNAL TABLE IF NOT EXISTS policyflow.policy_master (
    policy_id STRING,
    customer_id STRING,
    customer_name STRING,
    policy_type STRING,
    premium_amount DECIMAL(18,2),
    policy_start_date DATE,
    city STRING,
    region STRING,
    batch_id STRING,
    source_file STRING
)
STORED AS PARQUET
LOCATION 's3://dataquad-policyflow-2026/gold/policies/';
CREATE EXTERNAL TABLE IF NOT EXISTS policyflow.batch_summary (
    batch_id STRING,
    source_file STRING,
    region STRING,
    total_records BIGINT,
    valid_records BIGINT,
    invalid_records BIGINT,
    success_rate DOUBLE,
    total_premium DECIMAL(18,2)
)
STORED AS PARQUET
LOCATION 's3://dataquad-policyflow-2026/gold/batch_summaries/';
CREATE EXTERNAL TABLE IF NOT EXISTS policyflow.error_summary (
    batch_id STRING,
    source_file STRING,
    region STRING,
    error_type STRING,
    error_count BIGINT
)
STORED AS PARQUET
LOCATION 's3://dataquad-policyflow-2026/gold/error_summaries/';