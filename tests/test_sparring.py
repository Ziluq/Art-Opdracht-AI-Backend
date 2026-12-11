"""Sparringpartner zonder GPU of database: nep-Ollama, nep-beeldserver en nep-store.

Draaien: python -m unittest tests.test_sparring
"""

import asyncio
import io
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

    def __init__(self, replies, lora=LORA, chat_model=None, messages=None, works=WORKS, image_model=None,
                 system_prompt=None, custom=None):
        self.system_prompt = system_prompt
        self.custom = custom or {}  # store.custom_models per kind: {"image": {...}, "chat": {...}}
        self.replies, self.chats, self.saved = list(replies), [], []
        self.conv = {"id": "c" * 32, "lora_id": lora and lora["id"],
                     "messages": messages or [{"role": "user", "content": "Wat zie je?"}]}
        self.lora, self.chat_model, self.works, self.image_model = lora, chat_model, works, image_model

    async def chat(self, node, model, messages, **extra):
        self.chats.append({"model": model, "messages": [dict(m) for m in messages], **extra})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def run(self):
        self.tmp = tempfile.TemporaryDirectory()
        task = {"user_id": 1, "payload": {"conversation_id": self.conv["id"], "image_dir": self.tmp.name}}
        self.generate = AsyncMock(return_value=[getattr(self, "png", b"png")])
        with (
            patch.object(sparring.ollama, "chat", self.chat),
            patch.object(sparring.ollama, "unload", AsyncMock()),
            patch.object(sparring.imagegen, "unload", AsyncMock()),
            patch.object(sparring.imagegen, "generate", self.generate),
            patch.object(sparring.store, "get_conversation", return_value=self.conv),
            patch.object(sparring.store, "get_lora", return_value=self.lora),
            patch.object(sparring.store, "list_works", return_value=self.works),
            patch.object(sparring.store, "chat_model", return_value=self.chat_model),
            patch.object(sparring.store, "image_model", return_value=self.image_model),
            patch.object(sparring.store, "system_prompt", return_value=self.system_prompt),
            patch.object(sparring.store, "custom_models", side_effect=lambda kind: self.custom.get(kind, {})),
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
        # Zonder LoRA bestaat alleen sterkte 0: een andere sterkte wordt 0 in plaats van een fout. Met die fout gaf
        # het model het op en kreeg de student geen beeld.
        fake = Fake([tools(call("genereer_beelden", prompt="a sea", sterktes=[1, 2])), answer()], lora=None)
        saved = fake.run()
        self.assertEqual(saved[1]["meta"]["sterktes"], [0.0])
        [only] = fake.generate.await_args_list
        self.assertEqual(only.kwargs["loras"], [])
        self.assertEqual(only.args[1], trainer.BASE_MODEL)
        self.assertEqual(only.args[2], "a sea")
        self.assertIn(sparring.NO_LORA.strip(), fake.chats[0]["messages"][0]["content"])

    def test_het_beeldmodel_van_de_student_alleen_zonder_lora_met_zijn_eigen_maat(self):
        other = next(m for m in trainer.IMAGE_MODELS if m != trainer.BASE_MODEL)
        default = trainer.IMAGE_MODELS[trainer.BASE_MODEL]
        for lora, choice, expected, size in (
            (None, other, other, trainer.IMAGE_MODELS[other]["size"]),
            # een oude keuze buiten de vaste lijst: de standaard
            (None, "eigen/beeldmodel", trainer.BASE_MODEL, default["size"]),
            # een LoRA op een model buiten de lijst: zijn eigen model, met de maat van de standaard
            (LORA, other, LORA["base_model"], default["size"]),
        ):
            fake = Fake([tools(call("genereer_beelden", prompt="a sea", sterktes=[0])), answer()], lora=lora,
                        image_model=choice)
            fake.run()
            self.assertEqual(fake.generate.await_args.args[1], expected)
            self.assertEqual(fake.generate.await_args.kwargs["size"], size)

    def test_z_image_turbo_krijgt_guidance_0_de_andere_modellen_niets(self):
        # Zonder guidance_scale gebruikt diffusers 5.0: bij Turbo (gedistilleerd) traag en lelijk.
        for choice, guidance in (("Tongyi-MAI/Z-Image-Turbo", 0.0), (trainer.SD15, None)):
            fake = Fake([tools(call("genereer_beelden", prompt="a sea", sterktes=[0])), answer()], lora=None,
                        image_model=choice)
            fake.run()
            self.assertEqual(fake.generate.await_args.kwargs.get("guidance_scale"), guidance)
        with patch.object(trainer.store, "custom_models", return_value={}):  # geen database nodig
            self.assertEqual(trainer.generate_params("Tongyi-MAI/Z-Image-Turbo")["steps"], 9)

    def test_eigen_beeldmodel_met_zijn_eigen_instellingen(self):
        settings = {"size": "768x512", "steps": 12, "guidance_scale": 2.5, "negative_prompt": "blurry",
                    "train": {"model": {"name_or_path": "eigen/sdxl", "arch": "sdxl"}, "scheduler": "ddpm",
                              "resolution": [512], "guidance_scale": 6.0}}
        fake = Fake([tools(call("genereer_beelden", prompt="a sea", sterktes=[0])), answer()], lora=None,
                    image_model="eigen/sdxl", custom={"image": {"eigen/sdxl": {"label": "Eigen", "settings": settings}}})
        fake.run()
        self.assertEqual(fake.generate.await_args.args[1], "eigen/sdxl")
        kw = fake.generate.await_args.kwargs
        self.assertEqual((kw["size"], kw["steps"], kw["guidance_scale"], kw["negative_prompt"]),
                         ("768x512", 12, 2.5, "blurry"))

    def test_eigen_ollama_opties_alleen_voor_dat_taalmodel(self):
        custom = {"chat": {"eigen:8b": {"label": "eigen:8b", "settings": {"temperature": 0.2, "num_ctx": 8192}}}}
        fake = Fake([answer()], chat_model="eigen:8b", custom=custom)
        fake.run()
        self.assertEqual(fake.chats[0]["options"], {"num_ctx": 8192, "temperature": 0.2})
        fake = Fake([answer()], chat_model=None, custom=custom)  # het standaardmodel: zoals altijd
        fake.run()
        self.assertEqual(fake.chats[0]["options"], sparring.OPTIONS)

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
        sent = fake.chats[0]["messages"]
        self.assertEqual(sent[-1]["role"], "user")  # Qwen3.8 weigert een system-bericht dat niet vooraan staat
        self.assertTrue(sent[-1]["content"].startswith("Dat herken ik niet in mijn werk."))
        self.assertIn(sparring.REJECT_HINT, sent[-1]["content"])
        self.assertEqual([m["role"] for m in sent].count("system"), 1)
        self.assertNotIn("Instructie", str(fake.saved))  # alleen naar het model, niet opgeslagen

    def test_leeg_portfolio_staat_in_de_systeemprompt(self):
        # Zonder werk verzon het model "je werkt vaak met donkere kleuren" op een simpele "Hoi". Als extra bericht
        # achteraan maakte het model geen beelden meer (0/10 gemeten), dus het feit staat in de systeemprompt.
        fake = Fake([answer()], lora=None, messages=[{"role": "user", "content": "Hoi"}], works=[])
        fake.run()
        sent = fake.chats[0]["messages"]
        self.assertIn(sparring.EMPTY_PORTFOLIO.strip(), sent[0]["content"])
        self.assertEqual(sent[-1], {"role": "user", "content": "Hoi"})
        met_werk = Fake([answer()], messages=[{"role": "user", "content": "Hoi"}])
        met_werk.run()
        self.assertNotIn(sparring.EMPTY_PORTFOLIO.strip(), met_werk.chats[0]["messages"][0]["content"])

    def test_eigen_systeemprompt_vervangt_de_standaard_en_de_feiten_blijven(self):
        fake = Fake([answer()], lora=None, works=[], system_prompt="Eigen prompt.")
        fake.run()
        system = fake.chats[0]["messages"][0]
        self.assertEqual(system, {"role": "system", "content": "Eigen prompt." + sparring.NO_LORA + sparring.EMPTY_PORTFOLIO})
        standaard = Fake([answer()])
        standaard.run()
        self.assertEqual(standaard.chats[0]["messages"][0]["content"], sparring.SYSTEM)

    def test_tool_als_tekst_wordt_een_eerlijk_antwoord(self):
        # Gezien: "Genereer_beelden met prompt: 'a cat', sterkte [0]. Wat vind je van deze afbeelding?" zonder beeld.
        nep = answer('Genereer_beelden met prompt: "a cat", sterkte [0]. Wat vind je van deze afbeelding?')
        fake = Fake([nep], lora=None, works=[])
        self.assertEqual(fake.run(), [{"role": "assistant", "content": sparring.TOOL_FAILED}])
        self.assertEqual(fake.generate.await_count, 0)

    def test_een_aanbod_om_beelden_te_maken_blijft_staan(self):
        # Valse alarm gezien: "Laat me weten wat je wilt, dan maak ik beelden voor je." werd "Dat lukte me nu niet".
        tekst = "Laat me weten wat je wilt verkennen, dan maak ik beelden voor je."
        self.assertEqual(Fake([answer(tekst)], lora=None, works=[]).run()[-1]["content"], tekst)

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

    def test_portfolio_als_al_gedane_analyse_vooraan_alleen_de_werken_van_de_lora(self):
        fake = Fake([answer()])
        saved = fake.run()
        sent = fake.chats[0]["messages"]
        self.assertEqual([m["role"] for m in sent], ["system", "user", "assistant", "tool", "assistant", "user"])
        self.assertEqual(sent[2]["tool_calls"][0]["function"]["name"], "analyseer_portfolio")
        self.assertIn('"titel": "Werk 1"', sent[3]["content"])
        self.assertIn('"titel": "Werk 2"', sent[3]["content"])
        self.assertNotIn("Werk 3", sent[3]["content"])  # niet in de LoRA
        self.assertEqual(sent[-1]["content"], "Wat zie je?")
        # de nep-analyse wordt niet opgeslagen (wel het bewijs bij het antwoord)
        self.assertNotIn("analyseer_portfolio", [m.get("tool_name") for m in saved])
        self.assertNotIn("analyseer_portfolio", [t["function"]["name"] for t in fake.chats[0]["tools"]])

    def test_antwoord_zonder_beelden_krijgt_de_genoemde_werken_als_bewijs(self):
        saved = Fake([answer("In Werk 3 en werk 1 zie ik veel blauw. Wat bedoel je daarmee?")], lora=None).run()
        self.assertEqual([m["role"] for m in saved], ["assistant", "tool", "assistant"])  # zoals een echte aanroep
        self.assertEqual(saved[0]["tool_calls"][0]["function"]["name"], "toon_beelden")
        self.assertEqual([a["id"] for a in saved[1]["attachments"]], ["w1", "w3"])
        self.assertEqual(saved[2]["content"], "In Werk 3 en werk 1 zie ik veel blauw. Wat bedoel je daarmee?")

    # Selectie portfolio: met een LoRA bestaat alleen het werk waarop hij getraind is (w1, w2), niet w3.
    def test_met_lora_alleen_genoemde_werken_van_de_lora_als_bewijs(self):
        saved = Fake([answer("In Werk 3 en werk 1 zie ik veel blauw.")]).run()
        self.assertEqual([a["id"] for a in saved[1]["attachments"]], ["w1"])

    def test_met_lora_geen_werk_buiten_de_lora_tonen(self):
        saved = Fake([tools(call("toon_beelden", werk_ids=["w3"])), answer()]).run()
        self.assertTrue(saved[1]["content"].startswith("Fout:"))
        self.assertNotIn("w3", [a["id"] for m in saved for a in m.get("attachments", [])])

    def test_lora_waarvan_alle_werken_weg_zijn_ziet_geen_werk(self):
        lora = {**LORA, "dataset_id": "weg1,weg2"}
        fake = Fake([answer("Ik zie niets.")], lora=lora)
        saved = fake.run()
        sent = fake.chats[0]["messages"]
        self.assertTrue(sent[0]["content"].endswith(sparring.LORA_WORKS_GONE))
        self.assertNotIn("nog leeg", sent[0]["content"])  # de student heeft wel werk, alleen niet van deze LoRA
        self.assertNotIn("analyseer_portfolio", str(sent))
        self.assertEqual([m["role"] for m in saved], ["assistant"])  # geen bewijs uit het hele portfolio

    def test_geen_titel_genoemd_dan_de_werken_van_de_lora(self):
        saved = Fake([answer("Ik zie vaak blauw. Wat bedoel je?")]).run()
        self.assertEqual([a["id"] for a in saved[1]["attachments"]], ["w1", "w2"])

    def test_geen_extra_bewijs_als_het_er_al_is(self):
        shown = {"role": "tool", "tool_name": "toon_beelden", "content": "",
                 "attachments": [{"kind": "work", "id": "w1", "image": "", "label": "Werk 1"}]}
        cases = {
            "al getoond in het gesprek": Fake([answer("Ik zie blauw.")], messages=[shown, {"role": "user", "content": "x"}]),
            "afwijzen": Fake([answer("Werk 1 dus niet?")], messages=[{"role": "user", "content": "Dat herken ik niet"}]),
            "model toonde zelf": Fake([tools(call("toon_beelden", werk_ids=["w2"])), answer("Zoals Werk 1.")]),
            "titel 'Werk 1' is geen 'Werk 12'": Fake([answer("Werk 12?")], messages=[shown, {"role": "user", "content": "x"}]),
            "leeg portfolio": Fake([answer("Ik zie niets.")], works=[]),
        }
        for name, fake in cases.items():
            with self.subTest(name):
                saved = fake.run()
                self.assertLessEqual(sum(m["role"] == "tool" for m in saved), 1)
                self.assertNotIn("w1", [a["id"] for m in saved for a in m.get("attachments", [])])

    def test_model_ziet_de_gemaakte_beelden_maar_ze_worden_niet_opgeslagen(self):
        png = io.BytesIO()
        Image.new("RGB", (8, 8), (255, 0, 0)).save(png, "PNG")
        fake = Fake([tools(call("genereer_beelden", prompt="a tree", sterktes=[0, 1])), answer()])
        fake.png = png.getvalue()
        saved = fake.run()
        tool_sent = fake.chats[1]["messages"][-1]
        self.assertEqual(tool_sent["role"], "tool")
        self.assertEqual(len(tool_sent["images"]), 2)
        self.assertTrue(all(len(b64) > 20 for b64 in tool_sent["images"]))
        self.assertNotIn("images", next(m for m in saved if m["role"] == "tool"))

    def test_een_te_groot_beeld_laat_de_chat_niet_falen(self):
        # Een klein bestand met heel veel pixels: Pillow geeft DecompressionBombError, en dat is geen OSError.
        works = [{**w, "analysis": None} for w in WORKS]
        fake = Fake([answer()], lora=None, works=works)
        with patch.object(sparring.Image, "open", side_effect=Image.DecompressionBombError("te groot")):
            saved = fake.run()
        self.assertEqual(saved[-1]["content"], "Wat bedoelde je daarmee?")  # analyse én bewijs overgeslagen
        self.assertIn("beeld niet te lezen", fake.chats[0]["messages"][3]["content"])  # het analyse-resultaat

    def test_palet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = f"{tmp}/rood.png"
            Image.new("RGB", (10, 10), (255, 0, 0)).save(path)
            self.assertEqual(sparring.palette(path), [{"kleur": "#ff0000", "aandeel": 1.0}])


if __name__ == "__main__":
    unittest.main()
