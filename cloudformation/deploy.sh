#!/bin/bash

set -e

# Configuration
REGION="${AWS_REGION:-us-west-2}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Neptune Import Workflow Deployment${NC}"
echo "==========================================="
echo ""

# Check for required parameters file
if [ ! -f parameters.json ]; then
    echo -e "${RED}Error: parameters.json not found${NC}"
    echo "Please create parameters.json with your configuration."
    echo "See parameters.json.example for reference."
    exit 1
fi

# Parse parameters
NEPTUNE_DB_CLUSTER_ID=$(jq -r '.NeptuneDBClusterId' parameters.json)
NEPTUNE_DB_ENDPOINT=$(jq -r '.NeptuneDBEndpoint' parameters.json)
NEPTUNE_ANALYTICS_GRAPH_ID=$(jq -r '.NeptuneAnalyticsGraphId' parameters.json)
S3_BUCKET_NAME=$(jq -r '.S3BucketName' parameters.json)
S3_PREFIX=$(jq -r '.S3Prefix' parameters.json)
KMS_KEY_ID=$(jq -r '.KMSKeyId' parameters.json)
NEPTUNE_EXPORT_API_URL=$(jq -r '.NeptuneExportApiUrl' parameters.json)
VPC_ID=$(jq -r '.VpcId' parameters.json)
SUBNET_IDS=$(jq -r '.SubnetIds | join(",")' parameters.json)
NEPTUNE_SG_ID=$(jq -r '.NeptuneSecurityGroupId' parameters.json)

echo "Configuration:"
echo "  Region: $REGION"
echo "  Account: $ACCOUNT_ID"
echo "  Neptune DB: $NEPTUNE_DB_CLUSTER_ID"
echo "  Neptune Analytics: $NEPTUNE_ANALYTICS_GRAPH_ID"
echo "  S3 Bucket: $S3_BUCKET_NAME"
echo ""

# Step 1: Deploy IAM roles and security groups
echo -e "${YELLOW}Step 1: Deploying IAM roles and security groups...${NC}"
aws cloudformation deploy \
  --template-file neptune-import-workflow.yaml \
  --stack-name neptune-import-workflow \
  --parameter-overrides \
    NeptuneDBClusterId="$NEPTUNE_DB_CLUSTER_ID" \
    NeptuneDBEndpoint="$NEPTUNE_DB_ENDPOINT" \
    NeptuneAnalyticsGraphId="$NEPTUNE_ANALYTICS_GRAPH_ID" \
    S3BucketName="$S3_BUCKET_NAME" \
    S3Prefix="$S3_PREFIX" \
    KMSKeyId="$KMS_KEY_ID" \
    NeptuneExportApiUrl="$NEPTUNE_EXPORT_API_URL" \
    VpcId="$VPC_ID" \
    PrivateSubnetIds="$SUBNET_IDS" \
    NeptuneSecurityGroupId="$NEPTUNE_SG_ID" \
  --capabilities CAPABILITY_NAMED_IAM \
  --region "$REGION"

# Get outputs from first stack
LAMBDA_ROLE_ARN=$(aws cloudformation describe-stacks \
  --stack-name neptune-import-workflow \
  --query 'Stacks[0].Outputs[?OutputKey==`LambdaExecutionRoleArn`].OutputValue' \
  --output text \
  --region "$REGION")

IMPORT_ROLE_ARN=$(aws cloudformation describe-stacks \
  --stack-name neptune-import-workflow \
  --query 'Stacks[0].Outputs[?OutputKey==`NeptuneAnalyticsImportRoleArn`].OutputValue' \
  --output text \
  --region "$REGION")

LAMBDA_SG_ID=$(aws cloudformation describe-stacks \
  --stack-name neptune-import-workflow \
  --query 'Stacks[0].Outputs[?OutputKey==`LambdaSecurityGroupId`].OutputValue' \
  --output text \
  --region "$REGION")

echo -e "${GREEN}✓ IAM roles and security groups deployed${NC}"
echo ""

# Step 2: Package and deploy Lambda functions
echo -e "${YELLOW}Step 2: Deploying Lambda functions...${NC}"

NEPTUNE_CLUSTER_ARN="arn:aws:rds:$REGION:$ACCOUNT_ID:cluster:$NEPTUNE_DB_CLUSTER_ID"

aws cloudformation deploy \
  --template-file lambda-functions.yaml \
  --stack-name neptune-import-lambda-functions \
  --parameter-overrides \
    LambdaExecutionRoleArn="$LAMBDA_ROLE_ARN" \
    NeptuneAnalyticsImportRoleArn="$IMPORT_ROLE_ARN" \
    NeptuneAnalyticsGraphId="$NEPTUNE_ANALYTICS_GRAPH_ID" \
    NeptuneDBEndpoint="$NEPTUNE_DB_ENDPOINT" \
    S3BucketName="$S3_BUCKET_NAME" \
    S3Prefix="$S3_PREFIX" \
    KMSKeyId="$KMS_KEY_ID" \
    NeptuneExportApiUrl="$NEPTUNE_EXPORT_API_URL" \
    NeptuneClusterArn="$NEPTUNE_CLUSTER_ARN" \
    SubnetIds="$SUBNET_IDS" \
    SecurityGroupIds="$LAMBDA_SG_ID,$NEPTUNE_SG_ID" \
  --capabilities CAPABILITY_IAM \
  --region "$REGION"

echo -e "${GREEN}✓ Lambda function placeholders created${NC}"
echo ""

# Step 3: Deploy actual Lambda code
echo -e "${YELLOW}Step 3: Deploying Lambda function code...${NC}"

cd ../lambda

for func in export_neptune_to_s3 check_export_job_status check_graph_empty neptune_import check_import_status embedding_generator; do
    echo "  Packaging $func..."
    func_name=$(echo $func | tr '_' '-')
    zip -q ${func}.zip ${func}.py

    aws lambda update-function-code \
      --function-name $func_name \
      --zip-file fileb://${func}.zip \
      --region "$REGION" \
      > /dev/null

    rm ${func}.zip
done

cd ../cloudformation

echo -e "${GREEN}✓ Lambda code deployed${NC}"
echo ""

# Step 4: Get Lambda ARNs and deploy Step Functions
echo -e "${YELLOW}Step 4: Deploying Step Functions state machine...${NC}"

CHECK_GRAPH_EMPTY_ARN="arn:aws:lambda:$REGION:$ACCOUNT_ID:function:check-graph-empty"
EXPORT_NEPTUNE_ARN="arn:aws:lambda:$REGION:$ACCOUNT_ID:function:export-neptune-to-s3"
CHECK_EXPORT_ARN="arn:aws:lambda:$REGION:$ACCOUNT_ID:function:check-export-status"
NEPTUNE_IMPORT_ARN="arn:aws:lambda:$REGION:$ACCOUNT_ID:function:neptune-import"
CHECK_IMPORT_ARN="arn:aws:lambda:$REGION:$ACCOUNT_ID:function:check-import-status"
EMBEDDING_GEN_ARN="arn:aws:lambda:$REGION:$ACCOUNT_ID:function:embedding-generator"

aws cloudformation deploy \
  --template-file step-functions.yaml \
  --stack-name neptune-import-step-functions \
  --parameter-overrides \
    CheckGraphEmptyFunctionArn="$CHECK_GRAPH_EMPTY_ARN" \
    ExportNeptuneToS3FunctionArn="$EXPORT_NEPTUNE_ARN" \
    CheckExportStatusFunctionArn="$CHECK_EXPORT_ARN" \
    NeptuneImportFunctionArn="$NEPTUNE_IMPORT_ARN" \
    CheckImportStatusFunctionArn="$CHECK_IMPORT_ARN" \
    EmbeddingGeneratorFunctionArn="$EMBEDDING_GEN_ARN" \
  --capabilities CAPABILITY_IAM \
  --region "$REGION"

STATE_MACHINE_ARN=$(aws cloudformation describe-stacks \
  --stack-name neptune-import-step-functions \
  --query 'Stacks[0].Outputs[?OutputKey==`StateMachineArn`].OutputValue' \
  --output text \
  --region "$REGION")

echo -e "${GREEN}✓ Step Functions state machine deployed${NC}"
echo ""

# Summary
echo -e "${GREEN}=========================================${NC}"
echo -e "${GREEN}Deployment Complete!${NC}"
echo -e "${GREEN}=========================================${NC}"
echo ""
echo "Resources Created:"
echo "  Lambda Execution Role: $LAMBDA_ROLE_ARN"
echo "  Import Role: $IMPORT_ROLE_ARN"
echo "  State Machine: $STATE_MACHINE_ARN"
echo ""
echo "To start the workflow:"
echo "  aws stepfunctions start-execution \\"
echo "    --state-machine-arn $STATE_MACHINE_ARN \\"
echo "    --region $REGION"
echo ""
