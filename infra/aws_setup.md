# PolicyFlow - AWS Infrastructure Setup

## Project
Policy Data Standardization and Validation System

Team: DataQuad
AWS Region: ap-south-1 (Mumbai)

## Architecture

S3 Bronze → SQS → Lambda → Data Processing

Supporting services:
- IAM: Access control
- CloudWatch: Monitoring and logging
- DynamoDB: Batch-level idempotency
- SQS DLQ: Failed message handling

## AWS Resources

| Service | Resource Name |
|---|---|
| S3 | dataquad-policyflow-2026 |
| SQS | policyflow-ingestion-queue |
| Lambda | policyflow-processor |
| IAM | policyflow-lambda-role |
| DLQ | policyflow-dlq |
| DynamoDB | policyflow-processed-batches |

## S3 Folder Structure

- bronze/
  - england/
  - scotland/
  - wales/
- silver/
- gold/
- quarantine/
- config/
- reports/

## Lambda Configuration

- Runtime: Python 3.12
- Architecture: x86_64
- Memory: 512 MB
- Timeout: 60 seconds
- SQS batch size: 1

## Reliability

- SQS visibility timeout: 360 seconds
- Maximum receives: 5
- DLQ retention: 14 days
- CloudWatch log retention: 3 days
- DynamoDB conditional updates for batch tracking
- SHA-256 batch ID generation

## Testing

- S3 upload: Passed
- Automatic Lambda execution: Passed
- S3 file reading: Passed
- Region detection: Passed
- CloudWatch logging: Passed
- DynamoDB batch registration: Passed
- Local duplicate batch ID generation: Passed

## Pending Integration

- Schema mapping
- Data standardization
- Data validation
- Gold and quarantine output generation
- End-to-end pipeline testing

## Cost Optimization

- Event-driven serverless architecture
- Short CloudWatch log retention
- DynamoDB on-demand capacity
- Disable SQS trigger when testing is finished
- Monitor AWS usage and billing
