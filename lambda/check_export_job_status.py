import json
import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

session = boto3.Session()
credentials = session.get_credentials()


def sign_request(method, url, headers=None):
    """Sign HTTP request with AWS SigV4."""
    if headers is None:
        headers = {}

    request = AWSRequest(method=method, url=url, headers=headers)
    SigV4Auth(credentials, 'execute-api', session.region_name).add_auth(request)
    return dict(request.headers)


def handler(event, context):
    """
    Check status of Neptune export job.

    Input from previous step:
    - exportResult.exportApiUrl: The Neptune Export Service API endpoint
    - exportResult.jobId: The export job ID
    """
    import urllib3

    http = urllib3.PoolManager()

    # Get export result from event
    export_result = event.get('exportResult', event)

    export_api_url = export_result['exportApiUrl']
    job_id = export_result['jobId']

    # Check job status
    status_url = f"{export_api_url}/{job_id}"

    print(f"Checking export job status: {status_url}")

    try:
        # Sign the request
        signed_headers = sign_request('GET', status_url)

        response = http.request('GET', status_url, headers=signed_headers)

        if response.status != 200:
            raise Exception(f"Status API returned {response.status}: {response.data.decode('utf-8')}")

        result = json.loads(response.data.decode('utf-8'))
        job_status = result.get('status', 'unknown')

        print(f"Job status: {job_status}")
        print(f"Full API response: {json.dumps(result, indent=2)}")

        # Map Neptune export statuses to our workflow statuses
        if job_status in ['completed', 'succeeded']:
            # Neptune Export Service creates a subdirectory named after the job ID
            # The actual export data is at: outputS3Path/jobId/
            base_path = result.get('outputS3Path', export_result.get('exportPath'))
            # Remove 's3://' prefix if present, remove trailing slash, then reconstruct
            base_path = base_path.rstrip('/')
            actual_export_path = f"{base_path}/{job_id.replace('-', '')}"
            print(f"Using export path: {actual_export_path}")

            return {
                'status': 'COMPLETED',
                'jobId': job_id,
                'exportPath': actual_export_path
            }
        elif job_status in ['failed', 'cancelled']:
            return {
                'status': 'FAILED',
                'jobId': job_id,
                'error': f"Export job {job_status}"
            }
        else:
            # Still running or pending
            return {
                'status': 'IN_PROGRESS',
                'jobId': job_id,
                'exportPath': export_result.get('exportPath'),
                'exportApiUrl': export_api_url
            }

    except Exception as e:
        print(f"Error checking export status: {e}")
        import traceback
        traceback.print_exc()
        return {
            'status': 'FAILED',
            'error': str(e)
        }
