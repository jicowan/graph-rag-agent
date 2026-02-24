import boto3
import json
import os
from datetime import datetime

s3_client = boto3.client('s3', region_name='us-west-2')
ssm_client = boto3.client('ssm', region_name='us-west-2')


def handler(event, context):
    """Check if there's new Neptune export data in S3."""
    bucket = os.environ['S3_BUCKET_NAME']
    prefix = os.environ.get('S3_PREFIX', 'neptune-exports/')

    # Get last processed timestamp from SSM Parameter Store
    param_name = f"/neptune-analytics/{os.environ['GRAPH_ID']}/last-import-timestamp"

    try:
        response = ssm_client.get_parameter(Name=param_name)
        last_import_time = datetime.fromisoformat(response['Parameter']['Value'])
    except ssm_client.exceptions.ParameterNotFound:
        # First run - no previous import
        last_import_time = datetime(2000, 1, 1)

    # List objects in S3 to find new exports
    response = s3_client.list_objects_v2(
        Bucket=bucket,
        Prefix=prefix
    )

    if 'Contents' not in response:
        return {
            'hasNewData': False,
            'message': 'No export data found in S3'
        }

    # Find the newest export directory
    newest_export = None
    newest_time = last_import_time

    for obj in response['Contents']:
        if obj['LastModified'].replace(tzinfo=None) > newest_time:
            newest_time = obj['LastModified'].replace(tzinfo=None)
            # Extract export directory from key
            key_parts = obj['Key'].split('/')
            if len(key_parts) > 1:
                newest_export = '/'.join(key_parts[:-1])

    if newest_export and newest_time > last_import_time:
        return {
            'hasNewData': True,
            'exportPath': f"s3://{bucket}/{newest_export}",
            'exportTimestamp': newest_time.isoformat()
        }

    return {
        'hasNewData': False,
        'message': 'No new data since last import'
    }
