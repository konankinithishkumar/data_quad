SELECT
    COALESCE(SUM(total_records), 0) AS total_records,
    COALESCE(SUM(valid_records), 0) AS valid_records,
    COALESCE(SUM(invalid_records), 0) AS invalid_records,
    ROUND(
        100.0 * SUM(valid_records) /
        NULLIF(SUM(total_records), 0), 2
    ) AS success_rate,
    COUNT(DISTINCT batch_id) AS total_batches
FROM policyflow.batch_summary;
SELECT
    COUNT(*) AS total_policies,
    COALESCE(SUM(premium_amount), 0) AS total_premium,
    ROUND(AVG(premium_amount), 2) AS average_premium,
    COUNT(DISTINCT region) AS total_regions
FROM policyflow.policy_master;
SELECT
    region,
    COUNT(*) AS total_policies,
    SUM(premium_amount) AS total_premium,
    ROUND(AVG(premium_amount), 2) AS average_premium
FROM policyflow.policy_master
GROUP BY region
ORDER BY total_premium DESC;
SELECT
    policy_type,
    COUNT(*) AS total_policies,
    SUM(premium_amount) AS total_premium,
    ROUND(AVG(premium_amount), 2) AS average_premium
FROM policyflow.policy_master
GROUP BY policy_type
ORDER BY total_policies DESC;
SELECT
    region,
    SUM(total_records) AS total_records,
    SUM(valid_records) AS valid_records,
    SUM(invalid_records) AS invalid_records,
    ROUND(
        100.0 * SUM(valid_records) /
        NULLIF(SUM(total_records), 0), 2
    ) AS success_rate
FROM policyflow.batch_summary
GROUP BY region
ORDER BY success_rate DESC;
SELECT
    error_type,
    SUM(error_count) AS total_errors
FROM policyflow.error_summary
GROUP BY error_type
ORDER BY total_errors DESC;
SELECT
    region,
    error_type,
    SUM(error_count) AS total_errors
FROM policyflow.error_summary
GROUP BY region, error_type
ORDER BY region, total_errors DESC;
SELECT
    DATE_TRUNC('month', policy_start_date) AS month,
    COUNT(*) AS total_policies,
    SUM(premium_amount) AS total_premium
FROM policyflow.policy_master
GROUP BY DATE_TRUNC('month', policy_start_date)
ORDER BY month;