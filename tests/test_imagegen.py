"""Check voor de inference-client zonder node. Draai vanuit de repo-map met: python -m tests.test_imagegen"""
import asyncio
import base64
import os
import tempfile
from pathlib import Path

os.environ["INFERENCE_HOSTS"] = "10.0.0.5"
os.environ["LORA_DIR"] = tempfile.mkdtemp()
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "app.db")

import httpx

from app.util.inference import imagegen

SHA = "a" * 64
(Path(os.environ["LORA_DIR"]) / f"{SHA}.safetensors").write_bytes(b"lora")
PNG = base64.b64encode(b"png").decode()
calls = []


def err(status, code):
    return httpx.Response(status, json={"error": {"message": "", "type": "api_error", "code": code}})


def handler(req):
    assert str(req.url).startswith("http://10.0.0.5:8000/v1/"), req.url
    calls.append((req.method, req.url.path))
    posts = sum(1 for m, p in calls if p == "/v1/images/generations")
    if req.url.path == "/v1/loras":
        assert req.headers["content-length"] == "4"
        return httpx.Response(200, json={"id": SHA})
    if req.url.path == "/v1/images/generations":
        if posts == 1:
            return err(404, "lora_not_found")
        return httpx.Response(202, json={"id": f"job{posts}", "status": "queued"}, headers={"Retry-After": "0"})
    if req.url.path == "/v1/images/generations/job2":
        return err(404, "job_not_found")  # node herstart
    return httpx.Response(200, json={"data": [{"index": 0, "b64_json": PNG}]})


imagegen.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
pngs = asyncio.run(imagegen.generate(0, "m", "p", loras=[(SHA, 1.0)]))
assert pngs == [b"png"], pngs
assert [p for _, p in calls] == [
    "/v1/images/generations",  # lora_not_found
    "/v1/loras",
    "/v1/images/generations",  # 202 job2
    "/v1/images/generations/job2",  # job_not_found -> opnieuw
    "/v1/images/generations",  # 202 job3
    "/v1/images/generations/job3",
], calls
print("ok")

# Service-detectie: host 0 heeft alles, host 1 alleen de inference-server (rest weigert de verbinding).
from app.util.inference import nodes, ollama, toolkit

imagegen.HOSTS[:] = ["http://10.0.0.5", "http://10.0.0.6"]
imagegen.NODES = range(2)
toolkit.NODES = ollama.NODES = imagegen.NODES


def handler2(req):
    if req.url.host == "10.0.0.6" and req.url.port != 8000:
        raise httpx.ConnectError("refused", request=req)
    p = req.url.path
    if p == "/api/jobs":
        return httpx.Response(200, json={"jobs": []})
    if p == "/v1/status":
        busy = req.url.host == "10.0.0.5"  # host 0 heeft een lange wachtrij
        return httpx.Response(200, json={"state": "idle", "loaded_model": None, "queue": ["x"] * 5 * busy, "loras": []})
    if p == "/v1/models":
        return httpx.Response(200, json={"data": []})
    if p in ("/health", "/api/version"):
        return httpx.Response(200, json={})
    if p == "/api/ps":
        return httpx.Response(200, json={"models": []})
    if p == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "llama3:latest"}]})
    if p.startswith("/v1/loras/"):
        return httpx.Response(200, json={"deleted": True})
    raise AssertionError(req.url)


for m in (imagegen, ollama, toolkit):
    m.client = httpx.AsyncClient(transport=httpx.MockTransport(handler2))


async def check():
    assert await nodes.services() == {
        "http://10.0.0.5": {"imagegen": True, "ollama": True, "toolkit": True},
        "http://10.0.0.6": {"imagegen": True, "ollama": False, "toolkit": False},
    }
    assert await imagegen.pick_node("m") == 1  # geen ai-toolkit is geen reden om over te slaan
    assert await ollama.pick_node("llama3") == 0
    assert await toolkit.pick_node() == 0
    await ollama.unload(1)
    await imagegen.delete_lora(SHA)
    from app.util import litesqldb
    assert [(s["host"], s["toolkit"]) for s in litesqldb.services()] == [("http://10.0.0.5", True), ("http://10.0.0.6", False)]


asyncio.run(check())
print("ok services")
