from fastapi import APIRouter
from pydantic import BaseModel
import os

# Optional import: keep route functional even if openai is not installed
try:
    import openai  # type: ignore
except Exception:  # pragma: no cover - optional runtime dep
    openai = None  # type: ignore

router = APIRouter()

# Load API key from environment (do not hardcode secrets)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

class ChatRequest(BaseModel):
    """Request body for REST chat endpoint.
    - message: user's input text
    """
    message: str

@router.post("/chat")
async def chat_with_llm(req: ChatRequest):
    """Chat with an LLM over REST for simple integrations.
    - Uses OpenAI ChatCompletion when available and API key is configured.
    - Falls back to a static message when not configured.
    """
    if not openai or not OPENAI_API_KEY:
        return {"reply": "LLM is not configured on the server. Please set OPENAI_API_KEY."}

    openai.api_key = OPENAI_API_KEY
    response = openai.ChatCompletion.create(
        model="gpt-3.5-turbo",
        messages=[
            {"role": "system", "content": "You are a movie assistant, help user discover and explain movies."},
            {"role": "user", "content": req.message},
        ],
        temperature=0.6,
        max_tokens=300,
    )
    return {"reply": response.choices[0].message["content"]}
