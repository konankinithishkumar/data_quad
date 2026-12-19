import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)

from src.athena_utils import execute_query


st.set_page_config(
    page_title="PolicyFlow",
    page_icon="🛡️",
    layout="wide"
)

st.title("🛡️ PolicyFlow")
st.caption(
    "Data Quad | Insurance Data Intelligence Platform"
)

st.sidebar.header("Configuration")

mode = st.sidebar.radio(
    "Data source",
    ["Demo Mode", "Live AWS"]
)

bucket_name = os.getenv("POLICYFLOW_BUCKET")

if mode == "Live AWS" and not bucket_name:
    st.warning("Configure POLICYFLOW_BUCKET first.")
    st.stop()


@st.cache_data(ttl=60)
def fetch_data(query, bucket, mode, demo_data):

    if mode == "Demo Mode":
        return pd.DataFrame(demo_data)

    return execute_query(query, bucket)


if st.sidebar.button("Refresh Data"):
    st.cache_data.clear()
    st.rerun()


if mode == "Demo Mode":
    st.info(
        "Demo Mode: displaying illustrative data, "
        "not actual processed records."
    )


def numeric_columns(df, columns):

    for column in columns:
        df[column] = pd.to_numeric(
            df[column], errors="coerce"
        )

    return df


# Regional processing statistics

quality_query = """
SELECT
    region,
    SUM(total_records) AS total_records,
    SUM(valid_records) AS valid_records,
    SUM(invalid_records) AS invalid_records
FROM policyflow.batch_summary
GROUP BY region
ORDER BY region
"""

quality_demo = {
    "region": ["England", "Scotland", "Wales"],
    "total_records": [10000, 10000, 10000],
    "valid_records": [9500, 9500, 9500],
    "invalid_records": [500, 500, 500]
}


# Regional business statistics

business_query = """
SELECT
    region,
    COUNT(*) AS total_policies,
    SUM(premium_amount) AS total_premium,
    AVG(premium_amount) AS average_premium
FROM policyflow.policy_master
GROUP BY region
ORDER BY region
"""

business_demo = {
    "region": ["England", "Scotland", "Wales"],
    "total_policies": [9500, 9500, 9500],
    "total_premium": [25000000, 24000000, 26000000],
    "average_premium": [
        25000000 / 9500,
        24000000 / 9500,
        26000000 / 9500
    ]
}


# Policy type statistics

policy_query = """
SELECT
    region,
    policy_type,
    COUNT(*) AS total_policies,
    SUM(premium_amount) AS total_premium
FROM policyflow.policy_master
GROUP BY region, policy_type
"""

policy_demo = {
    "region": [
        "England", "England", "England",
        "Scotland", "Scotland", "Scotland",
        "Wales", "Wales", "Wales"
    ],
    "policy_type": [
        "Property", "Motor", "Health",
        "Property", "Motor", "Health",
        "Property", "Motor", "Health"
    ],
    "total_policies": [
        4000, 3500, 2000,
        3500, 4000, 2000,
        4500, 3000, 2000
    ],
    "total_premium": [
        12000000, 9000000, 4000000,
        10000000, 10000000, 4000000,
        14000000, 8000000, 4000000
    ]
}


# Error statistics

error_query = """
SELECT
    region,
    error_type,
    SUM(error_count) AS total_errors
FROM policyflow.error_summary
GROUP BY region, error_type
"""

error_demo = {
    "region": ["England", "Scotland", "Wales"] * 5,
    "error_type": [
        "INVALID_PREMIUM_FORMAT",
        "NON_POSITIVE_PREMIUM",
        "MISSING_CUSTOMER_NAME",
        "INVALID_DATE",
        "MISSING_POLICY_ID"
    ] * 3,
    "total_errors": [100] * 15
}


# Monthly premium trends

monthly_query = """
SELECT
    region,
    DATE_TRUNC('month', policy_start_date) AS month,
    SUM(premium_amount) AS total_premium
FROM policyflow.policy_master
GROUP BY
    region,
    DATE_TRUNC('month', policy_start_date)
ORDER BY month
"""

monthly_demo = {
    "region": ["England", "Scotland", "Wales"] * 3,
    "month": [
        "2026-01-01",
        "2026-01-01",
        "2026-01-01",
        "2026-02-01",
        "2026-02-01",
        "2026-02-01",
        "2026-03-01",
        "2026-03-01",
        "2026-03-01"
    ],
    "total_premium": [
        8000000, 7000000, 8000000,
        8000000, 8000000, 9000000,
        9000000, 9000000, 9000000
    ]
}


# Load all datasets

try:

    with st.spinner("Loading analytics..."):

        quality = fetch_data(
            quality_query, bucket_name,
            mode, quality_demo
        )

        business = fetch_data(
            business_query, bucket_name,
            mode, business_demo
        )

        policies = fetch_data(
            policy_query, bucket_name,
            mode, policy_demo
        )

        errors = fetch_data(
            error_query, bucket_name,
            mode, error_demo
        )

        monthly = fetch_data(
            monthly_query, bucket_name,
            mode, monthly_demo
        )

except Exception as e:

    st.error(f"Unable to load data: {e}")
    st.stop()


# Convert Athena string results into numbers

quality = numeric_columns(
    quality,
    ["total_records", "valid_records", "invalid_records"]
)

business = numeric_columns(
    business,
    ["total_policies", "total_premium", "average_premium"]
)

policies = numeric_columns(
    policies,
    ["total_policies", "total_premium"]
)

errors = numeric_columns(
    errors,
    ["total_errors"]
)

monthly = numeric_columns(
    monthly,
    ["total_premium"]
)

monthly["month"] = pd.to_datetime(
    monthly["month"], errors="coerce"
)


# Region filter

regions = sorted(
    set(quality["region"].dropna())
    | set(business["region"].dropna())
)

selected_regions = st.sidebar.multiselect(
    "Select Regions",
    regions,
    default=regions
)

quality = quality[
    quality["region"].isin(selected_regions)
].copy()

business = business[
    business["region"].isin(selected_regions)
].copy()

policies = policies[
    policies["region"].isin(selected_regions)
].copy()

errors = errors[
    errors["region"].isin(selected_regions)
].copy()

monthly = monthly[
    monthly["region"].isin(selected_regions)
].copy()


# Dashboard tabs

overview_tab, business_tab, quality_tab = st.tabs([
    "Processing Overview",
    "Business Analytics",
    "Data Quality"
])


# Processing overview

with overview_tab:

    total = quality["total_records"].sum()
    valid = quality["valid_records"].sum()
    invalid = quality["invalid_records"].sum()

    success_rate = (
        valid / total * 100
        if total > 0 else 0
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total Records", f"{total:,.0f}")
    c2.metric("Valid Records", f"{valid:,.0f}")
    c3.metric("Rejected Records", f"{invalid:,.0f}")
    c4.metric("Success Rate", f"{success_rate:.2f}%")

    st.progress(
        min(max(success_rate / 100, 0.0), 1.0)
    )

    st.subheader("Regional Processing Statistics")

    st.bar_chart(
        quality.set_index("region")[
            ["valid_records", "invalid_records"]
        ]
    )

    st.dataframe(
        quality,
        use_container_width=True,
        hide_index=True
    )


# Business analytics

with business_tab:

    total_policies = business["total_policies"].sum()
    total_premium = business["total_premium"].sum()

    average_premium = (
        total_premium / total_policies
        if total_policies > 0 else 0
    )

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Total Policies",
        f"{total_policies:,.0f}"
    )

    c2.metric(
        "Total Premium",
        f"£{total_premium:,.2f}"
    )

    c3.metric(
        "Average Premium",
        f"£{average_premium:,.2f}"
    )

    left, right = st.columns(2)

    with left:

        st.subheader("Premium by Region")

        st.bar_chart(
            business.set_index("region")[
                "total_premium"
            ]
        )

    with right:

        st.subheader("Policy Type Distribution")

        policy_counts = policies.groupby(
            "policy_type"
        )["total_policies"].sum()

        st.bar_chart(policy_counts)

    st.subheader("Monthly Premium Trends")

    monthly_trend = monthly.groupby(
        "month"
    )["total_premium"].sum().sort_index()

    st.line_chart(monthly_trend)

    st.subheader("Regional Business Summary")

    st.dataframe(
        business,
        use_container_width=True,
        hide_index=True
    )


# Data quality analytics

with quality_tab:

    st.subheader("Regional Validation Performance")

    quality["success_rate"] = (
        quality["valid_records"]
        / quality["total_records"].replace(0, float("nan"))
        * 100
    ).fillna(0).round(2)

    st.bar_chart(
        quality.set_index("region")["success_rate"]
    )

    st.subheader("Rejection Reasons")

    error_counts = errors.groupby(
        "error_type"
    )["total_errors"].sum().sort_values(
        ascending=False
    )

    st.bar_chart(error_counts, horizontal=True)

    st.subheader("Regional Error Breakdown")

    st.dataframe(
        errors,
        use_container_width=True,
        hide_index=True
    )

    st.caption(
        "A rejected record can contain multiple errors."
    )


st.divider()

st.caption(
    "PolicyFlow | Data Quad | "
    "S3 · Lambda · Glue · Athena · Streamlit"
)