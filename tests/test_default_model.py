"""Standaardtaalmodel downloaden bij de eerste verbinding met een node. Geen GPU of database nodig.

Draaien: python -m unittest tests.test_default_model
"""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from app.util import scheduler, sparring
from app.util.inference import imagegen, ollama

HOST = "http://node1"
UP = {HOST: {"imagegen": True, "ollama": True, "toolkit": False}}
DOWN = {HOST: {"imagegen": False, "ollama": False, "toolkit": False}}
CHAT = {"id": 1, "kind": "chat", "payload": {}}


class DefaultModel(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scheduler._preparing.clear()
        for p in (patch.object(imagegen, "HOSTS", [HOST]), patch.object(sparring, "CHAT_MODEL", "qwen3-vl:4b-instruct")):
            p.start()
            self.addCleanup(p.stop)

    async def run_prepare(self, old, new, on_node):
        self.release = asyncio.Event()

        async def pull(node, name, progress):
            await self.release.wait()  # de download duurt even

        with patch.object(ollama, "models", AsyncMock(return_value=on_node)), \
                patch.object(ollama, "pull", AsyncMock(side_effect=pull)) as self.pull:
            scheduler.prepare(old, new)
            await asyncio.sleep(0)
            yield
            self.release.set()
            await asyncio.gather(*scheduler._running)

    async def test_ontbrekend_model_wordt_gedownload_en_chats_wachten(self):
        claimed = []
        with patch.object(scheduler.store, "tasks", lambda s: [CHAT] if s == "queued" else []), \
                patch.object(scheduler.store, "claim_task", lambda i, h: claimed.append(i) or False):
            async for _ in self.run_prepare({}, UP, on_node=[]):
                self.pull.assert_awaited_once()
                self.assertEqual(self.pull.await_args.args[1], "qwen3-vl:4b-instruct")
                scheduler.tick(UP)
                self.assertEqual(claimed, [], "geen chat naar een node die het model nog downloadt")
            scheduler.tick(UP)
            self.assertEqual(claimed, [1], "na de download gaat de chat wel door")

    async def test_model_staat_er_al(self):
        async for _ in self.run_prepare({}, UP, on_node=["qwen3-vl:4b-instruct"]):
            pass
        self.pull.assert_not_awaited()

    async def test_alleen_bij_nieuwe_verbinding(self):
        async for _ in self.run_prepare(UP, UP, on_node=[]):
            pass
        self.pull.assert_not_awaited()
        async for _ in self.run_prepare(DOWN, UP, on_node=[]):  # node was offline en is terug
            pass
        self.pull.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
