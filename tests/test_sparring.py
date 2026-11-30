"""Sparringpartner zonder GPU of database: nep-Ollama, nep-beeldserver en nep-store.

Draaien: python -m unittest tests.test_sparring
"""

import asyncio
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from PIL import Image

from app.util import sparring, trainer

LORA = {"id": 7, "name": "Mijn stijl", "sha256": "ab" * 32, "base_model": "lora/basismodel",
        "trigger_word": "artlabx", "dataset_id": "w1,w2"}
WORKS = [{"id": f"w{i}", "title": f"Werk {i}", "medium": "", "tags": [], "description": "", "image":
          f"/api/portfolio/images/w{i}.png", "analysis": {"kleur": "blauw"}} for i in (1, 2, 3)]


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def not_found():
    request = httpx.Request("POST", "http://node/api/chat")
    return httpx.HTTPStatusError("404", request=request, response=httpx.Response(404, request=request))


class Fake:
    """Het model geeft achter elkaar deze antwoorden; elke chat-aanroep wordt bewaard."""

    def __init__(self, replies, lora=LORA, chat_model=None, messages=None):
        self.replies, self.chats, self.saved = list(replies), [], []
        self.conv = {"id": "c" * 32, "lora_id": lora and lora["id"],
                     "messages": messages or [{"role": "user", "content": "Wat zie je?"}]}
        self.lora, self.chat_model = lora, chat_model

    async def chat(self, node, model, messages, **extra):
        self.chats.append({"model": model, "messages": [dict(m) for m in messages], **extra})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def run(self):
        self.tmp = tempfile.TemporaryDirectory()
        task = {"user_id": 1, "payload": {"conversation_id": self.conv["id"], "image_dir": self.tmp.name}}
        self.generate = AsyncMock(return_value=[b"png"])
        with (
            patch.object(sparring.ollama, "chat", self.chat),
            patch.object(sparring.ollama, "unload", AsyncMock()),
            patch.object(sparring.imagegen, "unload", AsyncMock()),
            patch.object(sparring.imagegen, "generate", self.generate),
            patch.object(sparring.store, "get_conversation", return_value=self.conv),
            patch.object(sparring.store, "get_lora", return_value=self.lora),
            patch.object(sparring.store, "list_works", return_value=WORKS),
            patch.object(sparring.store, "chat_model", return_value=self.chat_model),
            patch.object(sparring.store, "add_generation"),
            patch.object(sparring.store, "set_work_analysis"),
            patch.object(sparring.store, "add_messages", side_effect=lambda u, c, new: self.saved.extend(new)),
        ):
            asyncio.run(sparring.run(task, 0))
        self.tmp.cleanup()
        return self.saved


def answer(text="Wat bedoelde je daarmee?"):
    return {"role": "assistant", "content": text}


def tools(*calls):
    return {"role": "assistant", "content": "", "tool_calls": list(calls)}


class SparringTest(unittest.TestCase):
    def test_met_en_zonder_lora_zelfde_prompt_seed_en_basismodel_van_de_lora(self):
        fake = Fake([tools(call("genereer_beelden", prompt="a tree", sterktes=[0, 1])), answer()])
        saved = fake.run()
        calls = fake.generate.await_args_list
        self.assertEqual(len(calls), 2)
        (_, model0, prompt0), kw0 = calls[0].args, calls[0].kwargs
        (_, model1, prompt1), kw1 = calls[1].args, calls[1].kwargs
        # De LoRA hoort bij zijn basismodel, ook voor het beeld zonder LoRA (anders vergelijk je twee modellen).
        self.assertEqual((model0, model1), ("lora/basismodel", "lora/basismodel"))
        self.assertEqual(prompt0, "artlabx a tree")
        self.assertEqual(prompt0, prompt1)
        self.assertEqual(kw0["seed"], kw1["seed"])
        self.assertEqual((kw0["loras"], kw1["loras"]), ([], [(LORA["sha256"], 1.0)]))
        tool = next(m for m in saved if m["role"] == "tool")
        self.assertEqual([a["label"] for a in tool["attachments"]], ["Zonder LoRA", "LoRA 1"])
        self.assertEqual(tool["meta"]["basismodel"], "lora/basismodel")

    def test_stijl_uitvergroten_sterkte_2_en_niet_hoger(self):
        fake = Fake([tools(call("genereer_beelden", prompt="a tree", sterktes=[2])),
                     tools(call("genereer_beelden", prompt="a tree", sterktes=[3])), answer()])
        saved = fake.run()
        self.assertEqual(fake.generate.await_args_list[0].kwargs["loras"], [(LORA["sha256"], 2.0)])
        results = [m["content"] for m in saved if m["role"] == "tool"]
        self.assertTrue(results[1].startswith("Fout: sterktes"), results[1])

    def test_zonder_lora_het_beeldmodel_uit_de_instellingen_en_geen_lora_sterkte(self):
        fake = Fake([tools(call("genereer_beelden", prompt="a sea", sterktes=[1])),
                     tools(call("genereer_beelden", prompt="a sea", sterktes=[0])), answer()], lora=None)
        saved = fake.run()
        self.assertEqual(saved[1]["content"], "Fout: er is geen LoRA gekozen, alleen sterkte 0 kan")
        [only] = fake.generate.await_args_list
        self.assertEqual(only.args[1], trainer.BASE_MODEL)
        self.assertEqual(only.args[2], "a sea")
        self.assertIn(sparring.NO_LORA.strip(), fake.chats[0]["messages"][0]["content"])

    def test_het_taalmodel_van_de_student(self):
        fake = Fake([answer()], chat_model="klein:1b")
        fake.run()
        self.assertEqual(fake.chats[0]["model"], "klein:1b")

    def test_gekozen_taalmodel_weg_dan_de_standaard(self):
        fake = Fake([not_found(), answer("Hallo")], chat_model="weg:1b")
        saved = fake.run()
        self.assertEqual([c["model"] for c in fake.chats], ["weg:1b", sparring.CHAT_MODEL])
        self.assertEqual(saved[-1]["content"], "Hallo")

    def test_standaardmodel_weg_geeft_een_fout(self):
        fake = Fake([not_found()])
        with self.assertRaises(httpx.HTTPStatusError):
            fake.run()

    def test_afwijzen_zet_een_extra_instructie_vlak_voor_het_antwoord(self):
        fake = Fake([answer()], messages=[{"role": "user", "content": "x"}, answer("Ik zie veel blauw."),
                                          {"role": "user", "content": "Dat herken ik niet in mijn werk."}])
        fake.run()
        last = fake.chats[0]["messages"][-1]
        self.assertEqual(last, {"role": "system", "content": sparring.REJECT_HINT})

    def test_dezelfde_tool_twee_keer_wordt_geweigerd(self):
        show = call("toon_beelden", werk_ids=["w1"])
        fake = Fake([tools(show), tools(show), answer()])
        saved = fake.run()
        results = [m for m in saved if m["role"] == "tool"]
        self.assertEqual(len(results[0]["attachments"]), 1)
        self.assertTrue(results[1]["content"].startswith("Fout: dit heb je al gedaan"))

    def test_alleen_eigen_werken_tonen(self):
        fake = Fake([tools(call("toon_beelden", werk_ids=["w2", "van-een-ander"])), answer()])
        saved = fake.run()
        tool = next(m for m in saved if m["role"] == "tool")
        self.assertEqual([a["id"] for a in tool["attachments"]], ["w2"])

    def test_analyse_alleen_de_werken_van_de_lora(self):
        fake = Fake([tools(call("analyseer_portfolio")), answer()])
        saved = fake.run()
        tool = next(m for m in saved if m["role"] == "tool")
        self.assertEqual(tool["meta"]["werken"], ["Werk 1", "Werk 2"])

    def test_palet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = f"{tmp}/rood.png"
            Image.new("RGB", (10, 10), (255, 0, 0)).save(path)
            self.assertEqual(sparring.palette(path), [{"kleur": "#ff0000", "aandeel": 1.0}])


if __name__ == "__main__":
    unittest.main()
