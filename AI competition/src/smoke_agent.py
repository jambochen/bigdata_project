"""Exercise the real ASGI endpoint using public synthetic data only.

AGENT_MODE=foundry_local enables a real local-model run. No cloud fallback.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from backend.app import app


async def main():
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client:
            response = await client.post("/api/agent/chat", json={"course_code": "DEMO101",
                "message": "Recommend three teachers for this course and check ranking robustness.",
                "smaa": {"samples": 5000, "seed": 42}})
            response.raise_for_status()
            data = response.json()
            print(json.dumps({k: data[k] for k in ("mode", "course_code", "answer", "tool_trace", "warnings")},
                             ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
