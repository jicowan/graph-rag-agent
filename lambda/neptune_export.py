import boto3
import os
import time


def handler(event, context):
    client = boto3.client('neptune', region_name='us-west-2')

    # Generate a unique export task identifier
    timestamp = int(time.time())
    export_task_id = f"neptune-export-{timestamp}"

    response = client.start_export_task(
        exportTaskIdentifier=export_task_id,
        sourceArn=os.environ['NEPTUNE_CLUSTER_ARN'],
        s3BucketName=os.environ['S3_BUCKET_NAME'],
        s3Prefix=os.environ.get('S3_PREFIX', 'neptune-exports/'),
        iamRoleArn=os.environ['EXPORT_ROLE_ARN'],
        kmsKeyId=os.environ['KMS_KEY_ID']
    )

    return {
        'exportTaskId': response['exportTaskId'],
        'status': 'IN_PROGRESS',
        's3ExportPath': f"s3://{os.environ['S3_BUCKET_NAME']}/{os.environ.get('S3_PREFIX', 'neptune-exports/')}{response['exportTaskId']}"
    }
