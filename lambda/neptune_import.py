import boto3
import os


def handler(event, context):
    client = boto3.client('neptune-graph', region_name='us-west-2')

    # Use exportPath from previous step if available, otherwise use env var
    export_path = event.get('exportResult', {}).get('exportPath', os.environ['S3_EXPORT_PATH'])

    print(f"Importing from: {export_path}")

    response = client.start_import_task(
        graphIdentifier=os.environ['GRAPH_ID'],
        source=export_path,
        format='CSV',
        roleArn=os.environ['IMPORT_ROLE_ARN']
    )

    return {'taskId': response['taskId'], 'status': 'INITIALIZING', 'source': export_path}
