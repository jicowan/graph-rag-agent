import boto3
import json
import os

neptune_client = boto3.client('neptune-graph', region_name='us-west-2')
bedrock_client = boto3.client('bedrock-runtime', region_name='us-west-2')

GRAPH_ID = os.environ['GRAPH_ID']
EMBEDDING_MODEL = 'amazon.titan-embed-text-v2:0'
BATCH_SIZE = 50


def generate_embedding(text: str) -> list:
    """Generate embedding using Bedrock Titan."""
    response = bedrock_client.invoke_model(
        modelId=EMBEDDING_MODEL,
        body=json.dumps({
            'inputText': text,
            'dimensions': 1024,
            'normalize': True
        })
    )
    result = json.loads(response['body'].read())
    return result['embedding']


def get_text_for_node(node: dict) -> str:
    """Extract text properties from node for embedding."""
    text_parts = []

    # Core identifiers
    for key in ['name', 'kind', 'namespace']:
        if key in node and node[key]:
            text_parts.append(f"{key}: {node[key]}")

    # Labels
    label_parts = []
    for key, value in node.items():
        if key.startswith('label.'):
            label_name = key.replace('label.', '')
            label_parts.append(f"{label_name}={value}")
    if label_parts:
        text_parts.append(f"labels: {', '.join(label_parts)}")

    # Status
    status_parts = []
    for key in ['status.phase', 'status.health_status', 'status.ready']:
        if key in node:
            status_parts.append(f"{key.replace('status.', '')}: {node[key]}")
    if status_parts:
        text_parts.append(f"status: {', '.join(status_parts)}")

    return ' | '.join(text_parts) if text_parts else None


def execute_query(query: str, params: dict = None):
    """Execute a query and return results."""
    kwargs = {
        'graphIdentifier': GRAPH_ID,
        'queryString': query,
        'language': 'OPEN_CYPHER'
    }
    if params:
        kwargs['parameters'] = params

    response = neptune_client.execute_query(**kwargs)
    return json.loads(response['payload'].read())


def handler(event, context):
    """Generate embeddings for nodes without them.

    Uses a marker property 'embedded' to track which nodes have embeddings.
    Neptune Analytics stores vectors separately via neptune.algo.vectors.upsert().
    """
    processed = 0
    errors = 0
    batch_count = 0

    print("Starting embedding generation...")

    while True:
        # Get nodes that haven't been embedded yet
        query = f"""
        MATCH (n)
        WHERE n.embedded IS NULL
        RETURN id(n) as nodeId, properties(n) as props
        LIMIT {BATCH_SIZE}
        """

        result = execute_query(query)

        if not result.get('results'):
            print("No more nodes to process")
            break

        batch_count += 1
        batch_size = len(result['results'])
        print(f"\nBatch {batch_count}: Processing {batch_size} nodes...")

        for idx, row in enumerate(result['results'], 1):
            node_id = row['nodeId']
            props = row['props']

            # Get node identifiers for logging
            node_kind = props.get('kind', 'Unknown')
            node_name = props.get('name', 'Unknown')

            print(f"  [{idx}/{batch_size}] Processing {node_kind}/{node_name} (ID: {node_id})")

            text = get_text_for_node(props)
            if not text:
                print(f"    ⚠ No text extracted, marking as embedded without vector")
                # Mark as embedded even if no text (to avoid reprocessing)
                mark_query = f"MATCH (n) WHERE id(n) = '{node_id}' SET n.embedded = true"
                execute_query(mark_query)
                continue

            print(f"    Text: {text[:100]}{'...' if len(text) > 100 else ''}")

            try:
                print(f"    → Generating embedding via Bedrock...")
                embedding = generate_embedding(text)
                print(f"    ✓ Generated embedding ({len(embedding)} dimensions)")

                # Neptune Analytics requires inlined values for CALL procedures
                embedding_str = '[' + ','.join(str(x) for x in embedding) + ']'

                # Upsert the vector (takes node ID string, not node object)
                print(f"    → Upserting vector to Neptune...")
                vector_query = f"""
                CALL neptune.algo.vectors.upsert("{node_id}", {embedding_str})
                YIELD node, embedding, success
                RETURN success
                """
                vector_result = execute_query(vector_query)
                print(f"    ✓ Vector upsert result: {vector_result}")

                # Mark node as embedded
                print(f"    → Marking node as embedded...")
                mark_query = f"""
                MATCH (n)
                WHERE id(n) = '{node_id}'
                SET n.embedded = true
                RETURN n.name
                """
                execute_query(mark_query)
                print(f"    ✓ Marked as embedded")
                processed += 1

            except Exception as e:
                errors += 1
                print(f"    ✗ ERROR embedding {node_kind}/{node_name}: {e}")
                import traceback
                traceback.print_exc()

        print(f"Batch {batch_count} complete: {batch_size} nodes processed (Total: {processed} processed, {errors} errors)")

    print(f"\nEmbedding generation complete!")
    print(f"Total nodes processed: {processed}")
    print(f"Total errors: {errors}")

    return {
        'processed_nodes': processed,
        'errors': errors,
        'status': 'COMPLETED'
    }
