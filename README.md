# Neptune Database to Neptune Analytics Import Workflow

Automated workflow to export data from Amazon Neptune Database, import it into Neptune Analytics, and generate vector embeddings for semantic search. It also includes an agent for querying the graph. This is meant to be used with [kube-kg](https://github.com/jicowan/kube-kg), a controller that synchronizes Kubernetes resources with Neptune. 

## Configuration

Before deploying this project, you need to configure your AWS environment settings.

### Required Environment Variables

1. **Copy the example environment file:**
   ```bash
   cp .env.example .env
   ```

2. **Edit `.env` and set the following required variables:**
   - `AWS_ACCOUNT_ID`: Your 12-digit AWS account ID
   - `AWS_REGION`: AWS region where your resources are deployed (e.g., `us-west-2`)
   - `GRAPH_ID`: Your Neptune Analytics graph identifier (format: `g-xxxxxxxxxxxxx`)

3. **Optional variables:**
   - `BEDROCK_MODEL_ID`: Bedrock model for the agent (default: `us.anthropic.claude-sonnet-4-20250514-v1:0`)
   - `EMBEDDING_MODEL`: Embedding model for vectors (default: `amazon.titan-embed-text-v2:0`)

### Configuration Files

The following files contain placeholders that need to be replaced with your actual values:

- **Kubernetes manifests** ([k8s/](k8s/)) - Replace `<AWS_ACCOUNT_ID>`, `<AWS_REGION>`, and `<NEPTUNE_GRAPH_ID>`
- **Step Functions** ([lambda/step-functions.json](lambda/step-functions.json)) - Replace `<AWS_ACCOUNT_ID>` and `<AWS_REGION>`
- **IAM policies** ([stepfunctions-policy.json](stepfunctions-policy.json)) - Replace `<AWS_ACCOUNT_ID>` and `<AWS_REGION>`

Example configurations with placeholders are available in the [examples/](examples/) folder.

### Security Note

**IMPORTANT:** Never commit your `.env` file or any files containing real AWS account IDs, graph IDs, or other sensitive information to version control. These are already included in [.gitignore](.gitignore).

## Overview

This solution provides an end-to-end workflow that:
1. Exports data from Neptune Database to S3 using Neptune Export Service
2. Imports the exported data into Neptune Analytics
3. Generates vector embeddings for all nodes using Amazon Bedrock Titan

## Architecture

```
Neptune Database (Property Graph)
    ↓ Export via Neptune Export Service (AWS Batch)
S3 Bucket (encrypted with KMS)
    ↓ Import Task
Neptune Analytics Graph
    ↓ Lambda Function
Bedrock Titan Embeddings → Vector Index
```

## Prerequisites

### AWS Resources Required

1. **Neptune Database** - Source property graph database
2. **Neptune Analytics Graph** - Target analytics graph (must be empty before first import)
3. **Neptune Export Service** - Deployed via CloudFormation QuickStart
4. **S3 Bucket** - For storing exports (with KMS encryption)
5. **VPC Configuration** - Proper security groups and networking

### IAM Permissions Required

- **Lambda Execution Role**: Access to Neptune Analytics, Bedrock, CloudWatch Logs
- **Import Role**: S3 read access, KMS decrypt permissions
- **Step Functions Role**: Lambda invoke permissions

## Quick Start

### 1. Deploy Neptune Export Service

Deploy the Neptune Export Service using the AWS-provided CloudFormation template.

**Documentation**: [Exporting data from Neptune using the Neptune Export tool](https://docs.aws.amazon.com/neptune/latest/userguide/export-service.html)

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

For detailed configuration options, refer to the [official documentation](https://docs.aws.amazon.com/neptune/latest/userguide/export-service.html).

### 2. Configure Security Groups

Add inbound rule to Neptune Database security group to allow Neptune Export Service access:

```bash
aws ec2 authorize-security-group-ingress \
  --group-id <neptune-db-security-group-id> \
  --protocol tcp \
  --port 8182 \
  --source-group <neptune-export-service-sg-id> \
  --region us-west-2
```

### 3. Deploy the Workflow

See the [cloudformation/](cloudformation/) directory for deployment templates.

```bash
cd cloudformation
./deploy.sh
```

### 4. Run the Workflow

```bash
aws stepfunctions start-execution \
  --state-machine-arn arn:aws:states:<AWS_REGION>:<AWS_ACCOUNT_ID>:stateMachine:neptune-import-pipeline \
  --region us-west-2
```

## Workflow Details

### Step 1: Check Graph Empty

Verifies the Neptune Analytics graph is empty before importing. If not empty, skips to embedding generation.

### Step 2: Export Neptune Database

Submits an export job to Neptune Export Service API:
- Uses SigV4 signing for authentication
- Creates timestamped S3 paths
- Exports in `neptuneStreamsJson` format

### Step 3: Monitor Export Status

Polls the export job status every 60 seconds until completion.

### Step 4: Import to Neptune Analytics

Starts an import task using the exported data:
- Format: `CSV` (Neptune's native format)
- Includes KMS encryption key for decryption

### Step 5: Monitor Import Status

Polls the import task status every 60 seconds until completion.

### Step 6: Generate Embeddings

For each node without embeddings:
1. Extracts text from node properties (name, kind, labels, status)
2. Generates 1024-dimension vector using Bedrock Titan
3. Stores vector in Neptune Analytics vector index
4. Marks node as embedded to prevent reprocessing

## Configuration

### Environment Variables

**export-neptune-to-s3 Lambda:**
- `NEPTUNE_ENDPOINT`: Neptune Database endpoint
- `S3_BUCKET_NAME`: S3 bucket for exports
- `S3_PREFIX`: S3 prefix for exports
- `NEPTUNE_EXPORT_API_URL`: Export Service API endpoint

**neptune-import Lambda:**
- `GRAPH_ID`: Neptune Analytics graph identifier
- `IMPORT_ROLE_ARN`: IAM role for import task
- `KMS_KEY_ID`: KMS key for S3 decryption
- `S3_EXPORT_PATH`: Default S3 export path

**embedding-generator Lambda:**
- `GRAPH_ID`: Neptune Analytics graph identifier

## Security Considerations

### Networking

- Neptune Database must be in VPC
- Neptune Export Service runs in same VPC
- Lambda functions need VPC access for Neptune Database connections
- Security groups must allow traffic on port 8182

### Encryption

- S3 bucket uses KMS encryption
- Import role needs `kms:Decrypt` permission
- Neptune Database uses IAM authentication

### IAM Roles

Three roles are required:
1. **Lambda Execution Role**: Executes Lambda functions
2. **Import Role**: Used by Neptune Analytics to read from S3
3. **Step Functions Role**: Orchestrates the workflow

## Troubleshooting

### Export Job Fails with Connection Timeout

**Problem**: Neptune Export Service cannot connect to Neptune Database.

**Solution**: Add inbound rule to Neptune DB security group allowing traffic from Export Service security group on port 8182.

### Import Task Fails with "Invalid Format"

**Problem**: Wrong format specified for import.

**Solution**: Use `CSV` format, not `OPEN_CYPHER`. Neptune exports use CSV format.

### Import Task Fails with "Source format should be specified"

**Problem**: Missing format parameter.

**Solution**: Ensure `format='CSV'` is included in `start_import_task` call.

### Import Task Fails with "Import Options should not be set"

**Problem**: Import options are only for Neptune-to-Neptune imports.

**Solution**: Remove `importOptions` parameter when importing from S3.

### Embeddings Not Found in Vector Search

**Problem**: Nodes have `embedded=True` but vectors not returning in searches.

**Solution**:
1. Check logs for errors during vector upsert
2. Re-run embedding generation with increased logging
3. Verify vectors with direct query: `CALL neptune.algo.vectors.get("node-id")`

### CRDs Not Appearing in Agent Responses

**Problem**: Karpenter CRDs exist but agent doesn't find them.

**Solution**:
1. Increase `topK` parameter in vector search (use 30-50 instead of 5-10)
2. Improve text extraction to include more CRD details
3. Check vector similarity scores - CRDs may rank lower than related resources

## Lambda Functions

### export-neptune-to-s3
Submits export job to Neptune Export Service using SigV4-signed HTTP requests.

### check-export-status
Polls export job status and returns completion state. Appends job ID to export path for actual data location.

### neptune-import
Starts Neptune Analytics import task from S3 export location.

### check-import-status
Polls import task status until completion or failure.

### embedding-generator
Generates and stores vector embeddings for nodes. Processes in batches of 50 with detailed logging.

## Monitoring

### CloudWatch Logs

Each Lambda function logs to CloudWatch:
- `/aws/lambda/export-neptune-to-s3`
- `/aws/lambda/check-export-status`
- `/aws/lambda/neptune-import`
- `/aws/lambda/check-import-status`
- `/aws/lambda/embedding-generator`

### Step Functions Console

Monitor workflow execution in AWS Step Functions console for visual progress tracking.

## Cost Optimization

1. **Batch Processing**: Embedding generator processes 50 nodes at a time
2. **Incremental Updates**: Only generates embeddings for new nodes
3. **Export Scheduling**: Run exports during off-peak hours
4. **Neptune Analytics**: Use provisioned capacity for predictable workloads

## Incremental Updates and Operations

### Workflow Behavior

The workflow is designed to be **idempotent** and safe to run multiple times:

**First Run:**
1. Graph is empty
2. Exports data from Neptune Database
3. Imports data into Neptune Analytics (bulk import)
4. Generates embeddings for all nodes

**Subsequent Runs:**
1. Graph has data
2. **Skips export and import steps** (avoiding failure since import requires empty graph)
3. Generates embeddings **only for nodes without embeddings**

### Adding New Data

#### Option 1: Use OpenCypher Queries (Recommended for Small Updates)

Add individual nodes/edges using OpenCypher `MERGE`:

```python
import boto3
import json

client = boto3.client('neptune-graph', region_name='us-west-2')

response = client.execute_query(
    graphIdentifier='<NEPTUNE_GRAPH_ID>',
    queryString='''
        MERGE (n:Pod {uid: $uid})
        SET n.name = $name,
            n.namespace = $namespace,
            n.creationTimestamp = $timestamp
    ''',
    language='OPEN_CYPHER',
    parameters={
        'uid': 'abc-123',
        'name': 'new-pod',
        'namespace': 'default',
        'timestamp': '2024-01-01T00:00:00Z'
    }
)
```

After adding new nodes, run the embedding generator Lambda to create vectors for them.

#### Option 2: Reset and Reimport (For Full Refresh)

If you need to completely refresh the data:

```bash
# 1. Reset the graph (deletes all data)
aws neptune-graph reset-graph \
  --graph-identifier <NEPTUNE_GRAPH_ID> \
  --skip-snapshot \
  --region us-west-2

# 2. Run the workflow (will export, import, and generate embeddings)
aws stepfunctions start-execution \
  --state-machine-arn arn:aws:states:<AWS_REGION>:<AWS_ACCOUNT_ID>:stateMachine:neptune-import-pipeline \
  --region us-west-2
```

#### Option 3: Scheduled Incremental Imports

Set up a Lambda function that runs on a schedule to:
1. Query your source system (e.g., K8s API) for new/updated resources
2. Use OpenCypher MERGE to upsert them into Neptune Analytics
3. Trigger embedding generation

Example EventBridge schedule:
```json
{
  "Schedule": "rate(1 hour)",
  "Target": {
    "Arn": "arn:aws:lambda:<AWS_REGION>:<AWS_ACCOUNT_ID>:function:sync-data",
    "Input": "{\"action\": \"sync\"}"
  }
}
```

### Monitoring Data State

Check if nodes need embeddings:
```cypher
MATCH (n) WHERE n.embedded IS NULL RETURN count(n)
```

Check total nodes with embeddings:
```cypher
MATCH (n) WHERE n.embedded = true RETURN count(n)
```

Verify vector embeddings exist:
```cypher
CALL neptune.algo.vectors.topKByEmbedding([...], {topK: 10})
YIELD node, score
RETURN node, score
```

### Best Practices

**For Continuous Updates:**
1. Use OpenCypher queries to add new data as it arrives
2. Run embedding generation periodically or after significant data additions
3. Monitor embedding coverage to ensure all nodes have vectors

**For Batch Updates:**
1. Export Neptune Database to S3
2. Reset Neptune Analytics graph
3. Run full import workflow
4. This approach works best for complete data refreshes

**For Testing:**
- Test queries on a small subset of data first
- Monitor CloudWatch logs during embedding generation
- Verify vector search returns expected results

### Limitations

- **No automatic change detection**: You must trigger the workflow or manually add data
- **No delta imports**: Cannot automatically detect what changed in Neptune Database
- **Bulk import requires empty graph**: Large-scale updates require reset
- **Manual triggering**: No built-in CDC (Change Data Capture)

### Future Enhancements

Consider implementing:
1. **Change Data Capture (CDC)**: Listen to Neptune Database changes via streams
2. **Incremental export tracking**: Track which exports have been processed
3. **Automated cleanup**: Remove nodes that no longer exist in source system
4. **Scheduled workflows**: Use EventBridge to trigger regular sync operations

## Support

For issues or questions:
1. Check CloudWatch Logs for error details
2. Review Step Functions execution history
3. Verify IAM permissions and security groups
4. Consult AWS documentation for Neptune and Bedrock
