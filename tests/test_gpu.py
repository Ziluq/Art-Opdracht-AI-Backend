"""Praten met de GPU-nodes zonder echte node: nep-clients en een nep-HTTP-transport.

Draaien: python -m unittest tests.test_gpu
"""

import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app.routes import ai


class SettingsModelsTest(unittest.TestCase):
    def test_een_node_die_niet_antwoordt_houdt_de_lijst_niet_op(self):
        # Een firewall die pakketten laat vallen: de verbinding hangt in plaats van geweigerd te worden.
        async def chat_models(node):
            if node == 1:
                await asyncio.sleep(60)
            return ["qwen3-vl:8b"]

        async def main():
            start = time.monotonic()
            models = await asyncio.wait_for(ai._chat_models(), 5)  # vóór de fix: TimeoutError na 5 s
            return models, time.monotonic() - start

        with (
            patch.object(ai.imagegen, "NODES", range(2)),
            patch.object(ai.ollama, "chat_models", chat_models),
            patch.object(ai, "NODE_SECONDS", 0.2),
        ):
            models, seconds = asyncio.run(main())
        self.assertEqual(models, ["qwen3-vl:8b"])
        self.assertLess(seconds, 2)


class DatasetUploadTest(unittest.TestCase):
    def test_beelden_gaan_in_stukjes_naar_de_node_niet_allemaal_in_het_geheugen(self):
        import tracemalloc

        from app.util.inference import toolkit

        received = {"bytes": 0}

        class Node(httpx.AsyncBaseTransport):  # httpx.MockTransport leest zelf het hele verzoek in
            async def handle_async_request(self, request):
                if request.url.path == "/api/datasets/create":
                    return httpx.Response(200, json={"name": "set"})
                async for chunk in request.stream:  # tellen, niet bewaren, zoals een netwerkverbinding
                    received["bytes"] += len(chunk)
                return httpx.Response(200, json={})

        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for i in range(30):  # 30 werken van 2 MB
                files.append(Path(tmp) / f"{i:03}.png")
                files[-1].write_bytes(bytes([i]) * 2_000_000)

            async def main():
                async with httpx.AsyncClient(transport=Node()) as client:
                    with patch.object(toolkit, "client", client), patch.object(toolkit, "HOSTS", ["http://n"]):
                        tracemalloc.start()
                        await toolkit.create_dataset(0, "set", files)
                        peak = tracemalloc.get_traced_memory()[1]
                        tracemalloc.stop()
                return peak

            peak = asyncio.run(main())
        self.assertGreater(received["bytes"], 60_000_000)  # alles is aangekomen
        self.assertLess(peak, 10_000_000)  # vóór de fix: ruim 60 MB tegelijk in het geheugen


if __name__ == "__main__":
    unittest.main()
