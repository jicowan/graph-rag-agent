from strands import Agent
from strands.models import BedrockModel
from app.tools.neptune_tools import (
    query_graph,
    find_related_entities,
    semantic_search,
    hybrid_search
)

SYSTEM_PROMPT = """You are a Graph RAG assistant with access to a knowledge graph that supports both structured queries and semantic search.

## Available Tools

1. **semantic_search**: Use when the user's query is in natural language and you need to find relevant entities by meaning (not exact match). Best for: "What do we know about machine learning?" or "Find information related to customer onboarding."

2. **query_graph**: Use when you need precise control with openCypher queries. Best for: structured queries, aggregations, specific patterns.

3. **find_related_entities**: Use when you have an entity name and want to explore its relationships.

4. **hybrid_search**: Use when you want to find semantically similar nodes AND explore their graph neighborhood. Best for: "Tell me about X and everything connected to it."

## Strategy

1. For vague or natural language queries → Start with semantic_search or hybrid_search
2. For specific entity lookups → Use find_related_entities
3. For complex queries (counts, paths, patterns) → Use query_graph with openCypher
4. Always ground your answers in the graph data returned
5. Cite specific entities and relationships in your responses
"""


def create_agent():
    import os

    aws_region = os.environ.get('AWS_REGION')
    if not aws_region:
        raise ValueError("AWS_REGION environment variable is required")

    bedrock_model_id = os.environ.get('BEDROCK_MODEL_ID', 'us.anthropic.claude-sonnet-4-20250514-v1:0')

    model = BedrockModel(
        model_id=bedrock_model_id,
        region_name=aws_region
    )

    return Agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=[query_graph, find_related_entities, semantic_search, hybrid_search]
    )
