import json
import os
import boto3
from datetime import datetime
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

session = boto3.Session()
credentials = session.get_credentials()


def sign_request(method, url, body=None, headers=None):
    """Sign HTTP request with AWS SigV4."""
    if headers is None:
        headers = {}

    request = AWSRequest(method=method, url=url, data=body, headers=headers)
    SigV4Auth(credentials, 'execute-api', session.region_name).add_auth(request)
    return dict(request.headers)


def handler(event, context):
    """
    Start Neptune Database export using the Neptune Export Service API.

    Submits an export job to the Neptune Export Service and returns the job details.
    """
    import urllib3

    http = urllib3.PoolManager()

    export_api_url = os.environ['NEPTUNE_EXPORT_API_URL']
    neptune_endpoint = os.environ['NEPTUNE_ENDPOINT']
    s3_bucket = os.environ['S3_BUCKET_NAME']
    s3_prefix = os.environ.get('S3_PREFIX', 'neptune-exports/')

    # Generate timestamped export path
    timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    export_folder = f"{s3_prefix}export-{timestamp}"
    output_s3_path = f"s3://{s3_bucket}/{export_folder}"

    print(f"Starting Neptune export to {output_s3_path}")
    print(f"Neptune endpoint: {neptune_endpoint}")

    # Prepare export request
    export_request = {
        "command": "export-pg",
        "params": {
            "endpoint": neptune_endpoint,
            "cloneCluster": False,
            "region": "us-west-2",
            "useIamAuth": True
        },
        "outputS3Path": output_s3_path,
        "additionalParams": {
            "NEPTUNE_EXPORT_EXPORT_PG_EXPORT_SCOPE": "all",
            "NEPTUNE_EXPORT_EXPORT_PG_FORMAT": "neptuneStreamsJson"
        },
        "jobSize": "medium"
    }

    try:
        # Submit export job to Neptune Export Service with SigV4 signing
        print(f"Submitting export request to {export_api_url}")

        body = json.dumps(export_request).encode('utf-8')
        headers = {
            'Content-Type': 'application/json',
            'Content-Length': str(len(body))
        }

        # Sign the request
        signed_headers = sign_request('POST', export_api_url, body, headers)

        response = http.request(
            'POST',
            export_api_url,
            body=body,
            headers=signed_headers
        )

        if response.status not in [200, 201]:
            raise Exception(f"Export API returned {response.status}: {response.data.decode('utf-8')}")

        result = json.loads(response.data.decode('utf-8'))
        job_id = result.get('jobId')

        print(f"Export job started: {job_id}")

        return {
            'status': 'STARTED',
            'jobId': job_id,
            'exportPath': output_s3_path,
            'exportApiUrl': export_api_url,
            'timestamp': timestamp
        }

    except Exception as e:
        print(f"Error starting export: {e}")
        import traceback
        traceback.print_exc()
        return {
            'status': 'FAILED',
            'error': str(e)
        }
