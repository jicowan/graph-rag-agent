#!/bin/bash

set -e

# Load environment variables from .env file if it exists
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

# Check required environment variables
if [ -z "$AWS_REGION" ]; then
    echo "Error: AWS_REGION environment variable is required"
    exit 1
fi

if [ -z "$AWS_ACCOUNT_ID" ]; then
    echo "Error: AWS_ACCOUNT_ID environment variable is required"
    exit 1
fi

REGION="$AWS_REGION"
ACCOUNT_ID="$AWS_ACCOUNT_ID"

# Get the Lambda execution role ARN from existing function
LAMBDA_ROLE=$(aws lambda get-function --function-name neptune-import --region $REGION --query 'Configuration.Role' --output text)
echo "Using Lambda role: $LAMBDA_ROLE"

# Get environment variables from existing neptune-import function
echo "Fetching environment variables from existing neptune-import function..."
GRAPH_ID=$(aws lambda get-function-configuration --function-name neptune-import --region $REGION --query 'Environment.Variables.GRAPH_ID' --output text)
IMPORT_ROLE_ARN=$(aws lambda get-function-configuration --function-name neptune-import --region $REGION --query 'Environment.Variables.IMPORT_ROLE_ARN' --output text)
KMS_KEY_ID=$(aws lambda get-function-configuration --function-name neptune-import --region $REGION --query 'Environment.Variables.KMS_KEY_ID' --output text)
S3_EXPORT_PATH=$(aws lambda get-function-configuration --function-name neptune-import --region $REGION --query 'Environment.Variables.S3_EXPORT_PATH' --output text)

# Extract S3 bucket and prefix from S3_EXPORT_PATH
S3_BUCKET_NAME=$(echo $S3_EXPORT_PATH | sed 's|s3://||' | cut -d'/' -f1)
S3_PREFIX=$(echo $S3_EXPORT_PATH | sed 's|s3://||' | cut -d'/' -f2-)

echo "Environment variables:"
echo "  GRAPH_ID: $GRAPH_ID"
echo "  S3_BUCKET_NAME: $S3_BUCKET_NAME"
echo "  S3_PREFIX: $S3_PREFIX"
echo "  KMS_KEY_ID: $KMS_KEY_ID"

# Get Neptune Database endpoint
NEPTUNE_ENDPOINT=$(aws neptune describe-db-clusters --region $REGION --query 'DBClusters[?DBClusterIdentifier==`db-neptune-1`].Endpoint' --output text)
echo "  NEPTUNE_ENDPOINT: $NEPTUNE_ENDPOINT"

# Get Neptune Export Service API URL
NEPTUNE_EXPORT_API_URL=$(aws cloudformation describe-stacks --stack-name NeptuneExportQuickStart --region $REGION --query 'Stacks[0].Outputs[?OutputKey==`NeptuneExportApiUri`].OutputValue' --output text)
echo "  NEPTUNE_EXPORT_API_URL: $NEPTUNE_EXPORT_API_URL"

cd lambda

# Package and deploy export-neptune-to-s3 function
echo "Deploying export-neptune-to-s3 function..."
zip -q export_neptune_to_s3.zip export_neptune_to_s3.py

if aws lambda get-function --function-name export-neptune-to-s3 --region $REGION &>/dev/null; then
    echo "Updating existing export-neptune-to-s3 function..."
    aws lambda update-function-code \
        --function-name export-neptune-to-s3 \
        --zip-file fileb://export_neptune_to_s3.zip \
        --region $REGION

    aws lambda update-function-configuration \
        --function-name export-neptune-to-s3 \
        --environment "Variables={NEPTUNE_ENDPOINT=$NEPTUNE_ENDPOINT,S3_BUCKET_NAME=$S3_BUCKET_NAME,S3_PREFIX=$S3_PREFIX,NEPTUNE_EXPORT_API_URL=$NEPTUNE_EXPORT_API_URL}" \
        --timeout 300 \
        --region $REGION
else
    echo "Creating export-neptune-to-s3 function..."
    aws lambda create-function \
        --function-name export-neptune-to-s3 \
        --runtime python3.11 \
        --role $LAMBDA_ROLE \
        --handler export_neptune_to_s3.handler \
        --zip-file fileb://export_neptune_to_s3.zip \
        --timeout 300 \
        --environment "Variables={NEPTUNE_ENDPOINT=$NEPTUNE_ENDPOINT,S3_BUCKET_NAME=$S3_BUCKET_NAME,S3_PREFIX=$S3_PREFIX,NEPTUNE_EXPORT_API_URL=$NEPTUNE_EXPORT_API_URL}" \
        --region $REGION
fi

# Package and deploy check-export-status function
echo "Deploying check-export-status function..."
zip -q check_export_job_status.zip check_export_job_status.py

if aws lambda get-function --function-name check-export-status --region $REGION &>/dev/null; then
    echo "Updating existing check-export-status function..."
    aws lambda update-function-code \
        --function-name check-export-status \
        --zip-file fileb://check_export_job_status.zip \
        --region $REGION
else
    echo "Creating check-export-status function..."
    aws lambda create-function \
        --function-name check-export-status \
        --runtime python3.11 \
        --role $LAMBDA_ROLE \
        --handler check_export_job_status.handler \
        --zip-file fileb://check_export_job_status.zip \
        --timeout 60 \
        --region $REGION
fi

# Update neptune-import function with the fixed code
echo "Updating neptune-import function..."
zip -q neptune_import.zip neptune_import.py
aws lambda update-function-code \
    --function-name neptune-import \
    --zip-file fileb://neptune_import.zip \
    --region $REGION

# Clean up zip files
rm export_neptune_to_s3.zip check_export_job_status.zip neptune_import.zip

cd ..

# Update Step Functions state machine
echo "Updating Step Functions state machine..."
aws stepfunctions update-state-machine \
    --state-machine-arn "arn:aws:states:$REGION:$ACCOUNT_ID:stateMachine:neptune-import-pipeline" \
    --definition file://lambda/step-functions.json \
    --region $REGION

echo ""
echo "✅ Deployment complete!"
echo ""
echo "To start the workflow, run:"
echo "aws stepfunctions start-execution --state-machine-arn arn:aws:states:$REGION:$ACCOUNT_ID:stateMachine:neptune-import-pipeline --region $REGION"
