import boto3


def handler(event, context):
    client = boto3.client('neptune', region_name='us-west-2')

    export_task_id = event['exportTaskId']

    response = client.describe_export_tasks(
        exportTaskIdentifier=export_task_id
    )

    task = response['exportTasks'][0]
    status = task['status']

    return {
        'exportTaskId': export_task_id,
        'status': status,
        's3ExportPath': event.get('s3ExportPath')
    }
