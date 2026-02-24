from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from app.agent import create_agent

app = FastAPI(title="Graph RAG Agent")
agent = create_agent()


class QueryRequest(BaseModel):
    question: str
    session_id: str = None


class QueryResponse(BaseModel):
    answer: str
    session_id: str


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    result = agent(request.question)
    return QueryResponse(
        answer=str(result),
        session_id=request.session_id or "default"
    )


@app.get("/health")
async def health():
    return {"status": "healthy"}
