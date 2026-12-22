import json
import httpx
from app.core.config import settings

async def call_chat(system_prompt: str, user_content: str, response_format="json") -> dict:
    """Shared low-level call to the local Ollama chat endpoint.

    Returns the parsed JSON object from the model's response content.
    Raises ValueError if the model did not return valid JSON. Raises
    httpx errors on connection/HTTP failures, which callers translate to
    HTTP responses.
    """
    payload = {
        "model": settings.ollama_model,
        "stream": False,
        "format": response_format,
        "options": {"temperature": 0.1},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    }
    async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
        response = await client.post(settings.ollama_base_url.rstrip("/") + "/api/chat", json=payload)
        response.raise_for_status()
    content = response.json().get("message", {}).get("content", "")
    try:
        result = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError("The local model returned invalid JSON.") from exc
    if not isinstance(result, dict):
        raise ValueError("Model response was not a JSON object.")
    return result


SYSTEM_PROMPT = """You are PrivateDoc AI, an enterprise document extraction assistant.
Use only facts present in the supplied document. Never invent missing values.
Return valid JSON only:
{
  "document_type": "short category",
  "summary": "brief factual summary",
  "fields": {
    "field_name": {
      "value": "value or null",
      "confidence": <your estimate from 0 to 1>,
      "evidence": [{"quote": "verbatim supporting text", "page": 1}]
    }
  }
}
Only include fields that are present in the document. Always give a confidence for each field;
it is your own estimate, not a calibrated probability.
Copy values exactly as written. Keep every line of a multiline address, in document order.
An evidence quote must be one continuous piece of the document that contains the value. Never join
a label to text that does not directly follow it. Page is an integer when known, otherwise null.
"""

ANALYSIS_FORMAT = {
    "type": "object",
    "properties": {
        "document_type": {"type": "string"},
        "summary": {"type": "string"},
        "fields": {"type": "object", "additionalProperties": {
            "type": "object",
            "properties": {
                "value": {"type": ["string", "null"]},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "evidence": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"quote": {"type": "string"}, "page": {"type": ["integer", "null"]}},
                    "required": ["quote", "page"]}},
            },
            "required": ["value", "confidence", "evidence"],
        }},
    },
    "required": ["document_type", "summary", "fields"],
}


async def analyze_document(text: str):
    user_content = (
        "Analyze this document. Extract useful key-value fields and summarize it. "
        "Keep evidence concise.\n\nDOCUMENT:\n" + text[:30000]
    )
    result = await call_chat(SYSTEM_PROMPT, user_content, ANALYSIS_FORMAT)
    result.setdefault("document_type", "unknown")
    result.setdefault("summary", "")
    result.setdefault("fields", {})
    result.setdefault("warnings", [])
    return result
