# CloudFormation Deployment

This directory contains CloudFormation templates and deployment scripts for the Neptune Import Workflow.

## Templates

- **neptune-import-workflow.yaml** - IAM roles, security groups, and networking
- **lambda-functions.yaml** - Lambda function definitions
- **step-functions.yaml** - Step Functions state machine
- **deploy.sh** - Automated deployment script

## Prerequisites

### 1. Neptune Export Service

Deploy the Neptune Export Service using the AWS-provided CloudFormation template.

**Documentation**: [Exporting data from Neptune using the Neptune Export tool](https://docs.aws.amazon.com/neptune/latest/userguide/export-service.html)

Quick deployment command:

```bash
aws cloudformation create-stack \
  --stack-name NeptuneExportQuickStart \
  --template-url https://s3.amazonaws.com/aws-neptune-customer-samples/neptune-export/install.yaml \
  --parameters \
    ParameterKey=VPCOnly,ParameterValue=true \
    ParameterKey=NeptuneVPC,ParameterValue=<your-vpc-id> \
    ParameterKey=NeptunePrivateSubnet1,ParameterValue=<subnet-1> \
    ParameterKey=NeptunePrivateSubnet2,ParameterValue=<subnet-2> \
  --capabilities CAPABILITY_IAM \
  --region us-west-2
```

**Important**: Wait for the stack to complete and note the `NeptuneExportApiUri` output - you'll need this for the parameters.json file.

For detailed configuration options and advanced setup, refer to the [Neptune Export Service documentation](https://docs.aws.amazon.com/neptune/latest/userguide/export-service.html).

### 2. Security Group Configuration

Add inbound rule to Neptune Database security group:

```bash
# Get Export Service security group ID from stack
EXPORT_SG=$(aws cloudformation describe-stacks \
  --stack-name NeptuneExportQuickStart \
  --query 'Stacks[0].Outputs[?OutputKey==`SecurityGroup`].OutputValue' \
  --output text)

# Add inbound rule to Neptune DB security group
aws ec2 authorize-security-group-ingress \
  --group-id <neptune-db-sg-id> \
  --protocol tcp \
  --port 8182 \
  --source-group $EXPORT_SG \
  --region us-west-2
```

### 3. Create Parameters File

Copy the example and fill in your values:

```bash
cp parameters.json.example parameters.json
```

Edit `parameters.json` with your configuration:

```json
{
  "NeptuneDBClusterId": "your-cluster-id",
  "NeptuneDBEndpoint": "your-cluster.region.neptune.amazonaws.com",
  "NeptuneAnalyticsGraphId": "g-xxxxx",
  "S3BucketName": "your-export-bucket",
  "S3Prefix": "neptune-exports/",
  "KMSKeyId": "arn:aws:kms:region:account:key/xxxxx",
  "NeptuneExportApiUrl": "https://xxxxx.execute-api.region.amazonaws.com/v1/neptune-export",
  "VpcId": "vpc-xxxxx",
  "SubnetIds": ["subnet-xxxxx", "subnet-yyyyy"],
  "NeptuneSecurityGroupId": "sg-xxxxx"
}
```

## Deployment

### Automated Deployment

Run the deployment script:

```bash
./deploy.sh
```

This will:
1. Deploy IAM roles and security groups
2. Deploy Lambda function placeholders
3. Update Lambda functions with actual code
4. Deploy Step Functions state machine

### Manual Deployment

If you prefer manual deployment:

#### Step 1: Deploy IAM and Networking

```bash
aws cloudformation deploy \
  --template-file neptune-import-workflow.yaml \
  --stack-name neptune-import-workflow \
  --parameter-overrides file://parameters.json \
  --capabilities CAPABILITY_NAMED_IAM \
  --region us-west-2
```

#### Step 2: Deploy Lambda Functions

Get outputs from first stack and deploy Lambda functions:

```bash
aws cloudformation deploy \
  --template-file lambda-functions.yaml \
  --stack-name neptune-import-lambda-functions \
  --parameter-overrides <parameters-from-stack-1> \
  --capabilities CAPABILITY_IAM \
  --region us-west-2
```

#### Step 3: Update Lambda Code

Package and deploy the actual Lambda code:

```bash
cd ../lambda

for func in export_neptune_to_s3 check_export_job_status check_graph_empty neptune_import check_import_status embedding_generator; do
    func_name=$(echo $func | tr '_' '-')
    zip ${func}.zip ${func}.py

    aws lambda update-function-code \
      --function-name $func_name \
      --zip-file fileb://${func}.zip \
      --region us-west-2

    rm ${func}.zip
done

cd ../cloudformation
```

#### Step 4: Deploy Step Functions

```bash
aws cloudformation deploy \
  --template-file step-functions.yaml \
  --stack-name neptune-import-step-functions \
  --parameter-overrides <lambda-arns> \
  --capabilities CAPABILITY_IAM \
  --region us-west-2
```

## Running the Workflow

After deployment, start the workflow:

```bash
STATE_MACHINE_ARN=$(aws cloudformation describe-stacks \
  --stack-name neptune-import-step-functions \
  --query 'Stacks[0].Outputs[?OutputKey==`StateMachineArn`].OutputValue' \
  --output text \
  --region us-west-2)

aws stepfunctions start-execution \
  --state-machine-arn $STATE_MACHINE_ARN \
  --region us-west-2
```

Monitor execution:

```bash
EXECUTION_ARN=<execution-arn-from-start-execution>

aws stepfunctions describe-execution \
  --execution-arn $EXECUTION_ARN \
  --region us-west-2
```

## Cleanup

To remove all resources:

```bash
# Delete Step Functions stack
aws cloudformation delete-stack \
  --stack-name neptune-import-step-functions \
  --region us-west-2

# Wait for deletion
aws cloudformation wait stack-delete-complete \
  --stack-name neptune-import-step-functions \
  --region us-west-2

# Delete Lambda functions stack
aws cloudformation delete-stack \
  --stack-name neptune-import-lambda-functions \
  --region us-west-2

aws cloudformation wait stack-delete-complete \
  --stack-name neptune-import-lambda-functions \
  --region us-west-2

# Delete main stack
aws cloudformation delete-stack \
  --stack-name neptune-import-workflow \
  --region us-west-2

aws cloudformation wait stack-delete-complete \
  --stack-name neptune-import-workflow \
  --region us-west-2
```

## Troubleshooting

### Stack Creation Fails

- Verify all parameter values are correct
- Check IAM permissions for CloudFormation
- Review CloudFormation events for specific errors

### Lambda Functions Not Updating

- Ensure Lambda code is in the correct directory
- Check Lambda execution role has required permissions
- Review Lambda function logs in CloudWatch

### Step Functions Execution Fails

- Check Lambda function logs for errors
- Verify Neptune Analytics graph is empty before first import
- Ensure security groups allow required traffic
- Confirm IAM roles have necessary permissions

## Customization

### Modify Lambda Timeout

Edit `lambda-functions.yaml` and change the `Timeout` property for the relevant function.

### Change Batch Size

Modify `BATCH_SIZE` in `embedding_generator.py` and redeploy.

### Add Additional Steps

Edit `step-functions.yaml` to add new states or modify the workflow logic.

## Cost Considerations

- **Lambda**: Pay per invocation and execution time
- **Step Functions**: Pay per state transition
- **Bedrock**: Pay per embedding generated
- **Neptune Analytics**: Pay per hour for provisioned capacity
- **S3**: Storage and data transfer costs

Estimated cost per workflow run (1000 nodes):
- Lambda: ~$0.50
- Step Functions: ~$0.01
- Bedrock: ~$0.10
- Total: ~$0.60 (excluding Neptune Analytics base cost)
