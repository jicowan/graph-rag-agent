import boto3
import os


def handler(event, context):
    client = boto3.client('neptune-graph', region_name='us-west-2')

    response = client.get_import_task(taskIdentifier=event['taskId'])

    return {
        'taskId': event['taskId'],
        'status': response['status']  # INITIALIZING, EXPORTING, ANALYZING_DATA, IMPORTING, SUCCEEDED, FAILED, etc.
    }
