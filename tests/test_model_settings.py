"""Integratietest met echte PostgreSQL uit .env: zelf beeld- en taalmodellen toevoegen, instellen en verwijderen
in Instellingen. Geen GPU of internet nodig (Hugging Face en Ollama zijn nep). Ruimt eigen rijen en accounts op.

Draaien: python -m unittest tests.test_model_settings
"""

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.util import sparring, store, trainer
from app.util.inference import toolkit
from main import app

PASSWORD = "Test-wachtwoord-123!"
MODELS = ["eigen-taal:8b", sparring.CHAT_MODEL]


def image_model(**change):
    body = {"label": "Mijn SDXL", "size": "1024x768", "steps": 25, "guidance_scale": 6.0, "negative_prompt": "blurry",
            "train": {"model": {"arch": "sdxl", "quantize": False, "quantize_te": False}, "scheduler": "ddpm",
                      "resolution": [1024], "guidance_scale": 6.0, "steps": 1500, "lr": 2e-4, "rank": 16}}
    return {**body, **change}


class ModelSettingsTest(unittest.TestCase):
    def test_beeld_en_taalmodellen_toevoegen_instellen_en_verwijderen(self):
        repo = f"test-{uuid4().hex[:8]}/sdxl"
        deleted = AsyncMock()
        with (
            patch("app.scheduler.run", new=AsyncMock()),
            patch("app.routes.ai._chat_models", new=AsyncMock(return_value=MODELS)),
            patch("app.routes.ai._diffusers_model", new=AsyncMock(side_effect=lambda m: m == repo)),
            TestClient(app) as client,
        ):
            name = f"test_{uuid4().hex[:20]}"
            client.post("/auth/register", json={"username": name, "password": PASSWORD})
            token = client.post("/auth/login", json={"username": name, "password": PASSWORD}).json()
            a = {"Authorization": "Bearer " + token["access_token"]}
            user = client.get("/auth/me", headers=a).json()["id"]
            url = "/api/settings/image-models/" + repo
            before = store.custom_models("image").get(trainer.SD15)
            try:
                # Vaste modellen: met hun waarden (ook de trainstandaarden), niet te verwijderen.
                settings = client.get("/api/settings", headers=a).json()
                sd15 = next(m for m in settings["image_models"] if m["id"] == trainer.SD15)
                self.assertTrue(sd15["builtin"])
                self.assertEqual(sd15["settings"]["train"]["rank"], 32)
                self.assertIn("sdxl", settings["image_archs"])
                self.assertFalse(sd15["changed"])
                fixed = "/api/settings/image-models/" + trainer.SD15
                self.assertEqual(client.delete(fixed, headers=a).status_code, 403)

                # Vast model aanpassen: geldt meteen, ook voor wie het gekozen heeft; terugzetten = weer de code.
                client.put("/api/settings", headers=a, json={"image_model": trainer.SD15})
                sd15_body = image_model(label="SD aangepast", size="512x512", steps=12, guidance_scale=None,
                                        negative_prompt=None, train={**sd15["settings"]["train"], "rank": 8})
                changed = client.put(fixed, headers=a, json=sd15_body)
                self.assertEqual(changed.status_code, 200, changed.text)
                mine = next(m for m in changed.json()["image_models"] if m["id"] == trainer.SD15)
                self.assertEqual((mine["label"], mine["builtin"], mine["changed"]), ("SD aangepast", True, True))
                self.assertEqual(trainer.generate_params(trainer.SD15), {"size": "512x512", "steps": 12})
                self.assertEqual(asyncio.run(self.train_args(user, trainer.SD15, check=False))["rank"], 8)
                self.assertEqual(client.post(fixed + "/reset", headers=a).status_code, 200)
                back = next(m for m in client.get("/api/settings", headers=a).json()["image_models"]
                            if m["id"] == trainer.SD15)
                self.assertEqual((back["label"], back["changed"]), (trainer.IMAGE_MODELS[trainer.SD15]["label"], False))
                self.assertEqual(trainer.generate_params(trainer.SD15), {"size": "512x512", "steps": 20})
                self.assertEqual(store.image_model(user), trainer.SD15)  # terugzetten haalt de keuze niet weg
                self.assertEqual(client.post("/api/settings/image-models/niet/hier/reset", headers=a).status_code, 404)

                # Toevoegen: bestaat het niet op Hugging Face, foute maat, onbekende arch of al in de lijst: geweigerd.
                new = "/api/settings/image-models"
                self.assertEqual(client.post(new, headers=a, json={**image_model(), "id": "bestaat/niet"}).status_code, 422)
                self.assertEqual(client.post(new, headers=a, json={**image_model(size="1000x7"), "id": repo}).status_code, 422)
                bad_arch = image_model(train={**image_model()["train"], "model": {"arch": "rm -rf"}})
                self.assertEqual(client.post(new, headers=a, json={**bad_arch, "id": repo}).status_code, 422)
                self.assertEqual(client.post(new, headers=a, json={**image_model(), "id": trainer.SD15}).status_code, 409)
                added = client.post(new, headers=a, json={**image_model(), "id": repo})
                self.assertEqual(added.status_code, 201, added.text)
                mine = next(m for m in added.json()["image_models"] if m["id"] == repo)
                self.assertFalse(mine["builtin"])
                self.assertEqual(mine["settings"]["train"]["model"]["name_or_path"], repo)  # altijd de id zelf
                self.assertEqual(client.post(new, headers=a, json={**image_model(), "id": repo}).status_code, 409)

                # Kiezen en gebruiken: genereren met zijn eigen maat, stappen, guidance en negatieve prompt.
                self.assertEqual(client.put("/api/settings", headers=a, json={"image_model": repo}).status_code, 200)
                self.assertEqual(trainer.chosen_model(user), repo)
                self.assertEqual(trainer.generate_params(repo), {"size": "1024x768", "steps": 25,
                                                                 "guidance_scale": 6.0, "negative_prompt": "blurry"})

                # Bewerken: iedereen mag; zonder guidance valt die weg.
                edited = client.put(url, headers=a, json=image_model(label="Nieuw", steps=30, guidance_scale=None))
                self.assertEqual(edited.status_code, 200, edited.text)
                self.assertEqual(trainer.generate_params(repo), {"size": "1024x768", "steps": 30, "negative_prompt": "blurry"})
                self.assertEqual(client.put("/api/settings/image-models/niet/hier", headers=a, json=image_model()).status_code, 404)

                # Training: de eigen steps, lr, rank en het model-blok gaan naar ai-toolkit.
                self.assertEqual(asyncio.run(self.train_args(user, repo))["rank"], 16)

                # Verwijderen kan niet zolang er een LoRA op staat; daarna wel, en de keuze valt terug.
                lora = store.add_lora(user, "op eigen model", "f" * 64, repo, "trig")
                self.assertEqual(client.delete(url, headers=a).status_code, 409)
                store.delete_lora(user, lora)
                self.assertEqual(client.delete(url, headers=a).status_code, 200)
                self.assertEqual(trainer.chosen_model(user), trainer.BASE_MODEL)
                self.assertIsNone(store.image_model(user))  # weer toevoegen zet hem niet ongevraagd terug
                self.assertEqual(client.delete(url, headers=a).status_code, 404)

                # Taalmodel: opties opslaan (niet voor de standaard), en verwijderen van de GPU-server.
                options = "/api/settings/chat-models/eigen-taal:8b/options"
                saved = client.put(options, headers=a, json={"temperature": 0.3, "num_ctx": 8192})
                self.assertEqual(saved.json()["chat_options"]["eigen-taal:8b"], {"temperature": 0.3, "num_ctx": 8192})
                self.assertEqual(client.put(options, headers=a, json={"temperature": 5}).status_code, 422)
                self.assertEqual(client.put(f"/api/settings/chat-models/{sparring.CHAT_MODEL}/options", headers=a,
                                            json={"temperature": 0.3}).status_code, 403)
                self.assertEqual(client.put("/api/settings/chat-models/weg:1b/options", headers=a, json={}).status_code, 404)
                self.assertEqual(client.delete(f"/api/settings/chat-models/{sparring.CHAT_MODEL}", headers=a).status_code, 403)
                with (
                    patch("app.routes.ai.imagegen.NODES", range(2)),
                    patch("app.routes.ai.ollama.models", new=AsyncMock(side_effect=[["eigen-taal:8b"], []])),
                    patch("app.routes.ai.ollama.delete", new=deleted),
                    patch("app.routes.ai._chat_models", new=AsyncMock(side_effect=[MODELS] + [[sparring.CHAT_MODEL]] * 2)),
                ):
                    gone = client.delete("/api/settings/chat-models/eigen-taal:8b", headers=a)
                self.assertEqual(gone.status_code, 200, gone.text)
                deleted.assert_awaited_once_with(0, "eigen-taal:8b")  # alleen op de node waar hij stond
                self.assertNotIn("eigen-taal:8b", gone.json()["chat_options"])
                self.assertEqual(client.get("/api/settings").status_code, 401)
            finally:
                if before is None:
                    store.delete_custom_model("image", trainer.SD15, unchoose=False)
                else:  # de echte database: een eigen aanpassing van SD 1.5 terugzetten zoals hij was
                    store.save_custom_model("image", trainer.SD15, before["label"], before["settings"])
                store.delete_custom_model("image", repo)
                store.delete_custom_model("chat", "eigen-taal:8b")
                client.delete("/auth/me", headers=a)

    async def train_args(self, user, repo, check=True):
        with tempfile.TemporaryDirectory() as tmp:
            items = []
            for i in range(trainer.MIN_WORKS):
                image = Path(tmp) / f"{i}.png"
                image.write_bytes(b"png")
                items.append([str(image), "een werk"])
            task = {"user_id": user, "payload": {"items": items, "base_model": repo}}
            train = AsyncMock(return_value="job-1")
            with (
                patch.object(toolkit, "create_dataset", AsyncMock(return_value="ds")),
                patch.object(toolkit, "train", train),
            ):
                await trainer._start(task, 0)
        kw = train.await_args.kwargs
        if not check:
            return kw
        self.assertEqual((kw["steps"], kw["lr"], kw["rank"], kw["scheduler"], kw["resolution"]),
                         (1500, 2e-4, 16, "ddpm", [1024]))
        self.assertEqual(kw["model"]["name_or_path"], repo)
        config = toolkit._job_config("n", "ds", "trig", **kw)["config"]["process"][0]
        self.assertEqual((config["network"]["linear"], config["train"]["lr"], config["train"]["steps"]), (16, 2e-4, 1500))
        return kw


if __name__ == "__main__":
    unittest.main()
