import boto3
import json
import os


def handler(event, context):
    """Check if Neptune Analytics graph is empty."""
    client = boto3.client('neptune-graph', region_name='us-west-2')
    graph_id = os.environ['GRAPH_ID']

    # Count total nodes in graph
    response = client.execute_query(
        graphIdentifier=graph_id,
        queryString='MATCH (n) RETURN count(n) as count',
        language='OPEN_CYPHER'
    )

    result = json.loads(response['payload'].read())
    node_count = result['results'][0]['count']

    return {
        'isEmpty': node_count == 0,
        'nodeCount': node_count,
        'action': 'PROCEED_WITH_IMPORT' if node_count == 0 else 'SKIP_IMPORT'
    }
