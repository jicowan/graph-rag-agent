# Configuration Examples

This folder contains example configuration files with placeholders for your AWS-specific values.

## Files

### Kubernetes Manifests ([k8s/](k8s/))

Example Kubernetes deployment files for running the Graph RAG Agent on Amazon EKS:

- **[deployment.yaml](k8s/deployment.yaml)** - Deployment configuration with container specs and environment variables
- **[serviceaccount.yaml](k8s/serviceaccount.yaml)** - Service account with IAM role annotation for IRSA
- **[service.yaml](k8s/service.yaml)** - Kubernetes service definition

**Placeholders to replace:**
- `<AWS_ACCOUNT_ID>` - Your 12-digit AWS account ID
- `<AWS_REGION>` - Your AWS region (e.g., `us-west-2`)
- `<NEPTUNE_GRAPH_ID>` - Your Neptune Analytics graph ID (e.g., `g-xxxxxxxxxxxxx`)

### Lambda & Step Functions

- **[lambda/step-functions.json](lambda/step-functions.json)** - Step Functions state machine definition
- **[stepfunctions-policy.json](stepfunctions-policy.json)** - IAM policy for Step Functions execution role

**Placeholders to replace:**
- `<AWS_ACCOUNT_ID>` - Your 12-digit AWS account ID
- `<AWS_REGION>` - Your AWS region (e.g., `us-west-2`)

## Usage

1. Copy the example files to your working directory
2. Replace all placeholders (`<PLACEHOLDER_NAME>`) with your actual values
3. Apply or deploy the configurations

Example:
```bash
# Copy k8s files and replace placeholders
cp examples/k8s/* k8s/
# Edit k8s files to replace placeholders with your values
# Then apply to your cluster
kubectl apply -f k8s/
```

## Security

These example files contain placeholders only. **Never commit files with real AWS account IDs, graph IDs, or other sensitive information** to version control.
