import boto3
import json
import os
from strands import tool

AWS_REGION = os.environ.get('AWS_REGION')
if not AWS_REGION:
    raise ValueError("AWS_REGION environment variable is required")

neptune_client = boto3.client('neptune-graph', region_name=AWS_REGION)
bedrock_client = boto3.client('bedrock-runtime', region_name=AWS_REGION)

GRAPH_ID = os.environ.get('GRAPH_ID')
if not GRAPH_ID:
    raise ValueError("GRAPH_ID environment variable is required")

EMBEDDING_MODEL = os.environ.get('EMBEDDING_MODEL', 'amazon.titan-embed-text-v2:0')


def format_results(payload: bytes) -> str:
    """Format query results for LLM consumption."""
    data = json.loads(payload)
    if not data.get('results'):
        return "No results found."

    formatted = []
    for row in data['results'][:20]:  # Limit results
        formatted.append(json.dumps(row, indent=2))
    return '\n'.join(formatted)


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


@tool
def query_graph(query: str) -> str:
    """Execute an openCypher query against Neptune Analytics.

    Args:
        query: An openCypher query to find relevant graph data

    Returns:
        Query results as formatted text
    """
    response = neptune_client.execute_query(
        graphIdentifier=GRAPH_ID,
        queryString=query,
        language='OPEN_CYPHER'
    )
    return format_results(response['payload'].read())


@tool
def semantic_search(search_text: str, top_k: int = 10) -> str:
    """Find nodes semantically similar to the search text using vector embeddings.

    Use this for fuzzy/semantic matching when you don't know exact entity names.

    Args:
        search_text: Natural language text to search for similar entities
        top_k: Number of similar nodes to return (default: 10)

    Returns:
        Nodes most semantically similar to the search text
    """
    # Generate embedding for search text
    query_embedding = generate_embedding(search_text)

    # Neptune Analytics requires inlined values for CALL procedures
    embedding_str = '[' + ','.join(str(x) for x in query_embedding) + ']'

    # Vector similarity search in Neptune Analytics
    query = f"""
    CALL neptune.algo.vectors.topKByEmbedding(
        {embedding_str},
        {{
            topK: {top_k}
        }}
    )
    YIELD node, score
    RETURN node, score
    ORDER BY score DESC
    """

    response = neptune_client.execute_query(
        graphIdentifier=GRAPH_ID,
        queryString=query,
        language='OPEN_CYPHER'
    )
    return format_results(response['payload'].read())


@tool
def find_related_entities(entity_name: str, relationship_type: str = None) -> str:
    """Find entities related to a given entity in the knowledge graph.

    Args:
        entity_name: Name of the entity to find relationships for
        relationship_type: Optional filter for relationship type

    Returns:
        Related entities and their relationships
    """
    rel_filter = f":{relationship_type}" if relationship_type else ""
    query = f"""
    MATCH (n)-[r{rel_filter}]-(m)
    WHERE n.name CONTAINS '{entity_name}'
    RETURN n, type(r) as relationship, m
    LIMIT 20
    """
    return query_graph(query)


@tool
def hybrid_search(search_text: str, hops: int = 1) -> str:
    """Perform hybrid search: find semantically similar nodes, then expand via graph traversal.

    Best for: "Tell me about X and its relationships" where X is described in natural language.

    Args:
        search_text: Natural language description of what to find
        hops: Number of relationship hops to traverse from matched nodes (default: 1)

    Returns:
        Matched nodes and their graph neighborhood
    """
    # Generate embedding for search text
    query_embedding = generate_embedding(search_text)

    # Neptune Analytics requires inlined values for CALL procedures
    embedding_str = '[' + ','.join(str(x) for x in query_embedding) + ']'

    # Vector search + graph expansion
    query = f"""
    CALL neptune.algo.vectors.topKByEmbedding(
        {embedding_str},
        {{
            topK: 5
        }}
    )
    YIELD node as startNode, score
    MATCH path = (startNode)-[*1..{hops}]-(connected)
    RETURN startNode, score, collect(path) as paths
    LIMIT 50
    """

    response = neptune_client.execute_query(
        graphIdentifier=GRAPH_ID,
        queryString=query,
        language='OPEN_CYPHER'
    )
    return format_results(response['payload'].read())
