"""Integratietest met echte PostgreSQL uit .env: gesprekken zijn privé en te verwijderen, en de modelkeuze
in Instellingen hoort bij het account. Geen GPU nodig. Ruimt eigen testaccounts op.

Draaien: python -m unittest tests.test_conversations
"""

import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.util import sparring, store, trainer
from main import app

PASSWORD = "Test-wachtwoord-123!"
MODELS = ["qwen3-vl:2b", "qwen3-vl:2b-instruct"]
IMAGES = sorted({trainer.BASE_MODEL, "eigen/beeldmodel"})


class ConversationsTest(unittest.TestCase):
    def test_privé_verwijderbaar_en_modelkeuze_per_student(self):
        with (
            patch("app.scheduler.run", new=AsyncMock()),
            patch("app.routes.ai._chat_models", new=AsyncMock(return_value=MODELS)),
            patch("app.routes.ai._image_models", new=AsyncMock(return_value=IMAGES)),
            TestClient(app) as client,
        ):
            headers = []
            for _ in range(2):
                name = f"test_{uuid4().hex[:20]}"
                client.post("/auth/register", json={"username": name, "password": PASSWORD})
                token = client.post("/auth/login", json={"username": name, "password": PASSWORD}).json()
                headers.append({"Authorization": "Bearer " + token["access_token"]})
            a, b = headers
            try:
                # Gesprek van A: B ziet het niet in de lijst, kan het niet openen, beantwoorden of verwijderen.
                conv = client.post("/api/conversations", headers=a, json={}).json()
                url = "/api/conversations/" + conv["id"]
                self.assertEqual(client.post(url + "/messages", headers=a, json={"content": "Hoi"}).status_code, 202)
                self.assertEqual([c["id"] for c in client.get("/api/conversations", headers=a).json()], [conv["id"]])
                self.assertEqual(client.get("/api/conversations", headers=b).json(), [])
                self.assertEqual(client.get(url, headers=b).status_code, 404)
                self.assertEqual(client.post(url + "/messages", headers=b, json={"content": "x"}).status_code, 404)
                self.assertEqual(client.delete(url, headers=b).status_code, 404)
                self.assertEqual(client.get(url).status_code, 401)
                self.assertEqual(client.get(url, headers=a).json()["messages"], [{"role": "user", "content": "Hoi"}])
                # Taak van A: B ziet hem niet.
                self.assertEqual(client.get("/api/tasks", headers=b).json(), [])
                [task] = client.get("/api/tasks", headers=a).json()
                self.assertEqual(task["payload"], {"conversation_id": conv["id"]})  # geen paden naar buiten

                # Een LoRA van een ander kan niet in je gesprek.
                user_b = client.get("/auth/me", headers=b).json()["id"]
                other = store.add_lora(user_b, "van b", "e" * 64, "base", "trig")
                self.assertEqual(client.post("/api/conversations", headers=a, json={"lora_id": other}).status_code, 404)

                # Verwijderen: helemaal weg.
                self.assertEqual(client.delete(url, headers=a).status_code, 204)
                self.assertEqual(client.get(url, headers=a).status_code, 404)
                self.assertEqual(client.get("/api/conversations", headers=a).json(), [])

                # Modelkeuze: standaard, kiezen, alleen geschikte modellen, per account, terug naar standaard.
                start = client.get("/api/settings", headers=a).json()
                self.assertEqual(start, {"chat_model": None, "default_chat_model": sparring.CHAT_MODEL,
                                         "chat_models": MODELS, "image_model": None,
                                         "default_image_model": trainer.BASE_MODEL, "image_models": IMAGES,
                                         "trainable_image_models": list(trainer.TRAIN)})
                saved = client.put("/api/settings", headers=a, json={"chat_model": "qwen3-vl:2b-instruct"})
                self.assertEqual(saved.json()["chat_model"], "qwen3-vl:2b-instruct")
                self.assertEqual(client.get("/api/settings", headers=a).json()["chat_model"], "qwen3-vl:2b-instruct")
                self.assertIsNone(client.get("/api/settings", headers=b).json()["chat_model"])
                bad = client.put("/api/settings", headers=a, json={"chat_model": "llama3:8b"})
                self.assertEqual(bad.status_code, 422)
                self.assertEqual(client.get("/api/settings", headers=a).json()["chat_model"], "qwen3-vl:2b-instruct")
                self.assertIsNone(client.put("/api/settings", headers=a, json={"chat_model": ""}).json()["chat_model"])

                # Beeldmodel: kiezen laat het taalmodel staan, alleen uit de lijst, per account.
                client.put("/api/settings", headers=a, json={"chat_model": "qwen3-vl:2b"})
                saved = client.put("/api/settings", headers=a, json={"image_model": "eigen/beeldmodel"}).json()
                self.assertEqual((saved["image_model"], saved["chat_model"]), ("eigen/beeldmodel", "qwen3-vl:2b"))
                self.assertIsNone(client.get("/api/settings", headers=b).json()["image_model"])
                self.assertEqual(client.put("/api/settings", headers=a, json={"image_model": "niet/hier"}).status_code, 422)
                self.assertEqual(client.get("/api/settings", headers=a).json()["image_model"], "eigen/beeldmodel")

                # Model toevoegen: een taak in de wachtrij; wat er al is of al komt geeft 409, rare namen 422.
                added = client.post("/api/settings/chat-models", headers=a, json={"name": "nieuw-model"})
                self.assertEqual(added.status_code, 202)
                self.assertEqual((added.json()["kind"], added.json()["payload"]), ("chat_model", {"name": "nieuw-model:latest"}))
                self.assertEqual(client.post("/api/settings/chat-models", headers=b, json={"name": "nieuw-model:latest"}).status_code, 409)
                self.assertEqual(client.post("/api/settings/chat-models", headers=a, json={"name": "qwen3-vl:2b"}).status_code, 409)
                self.assertEqual(client.post("/api/settings/chat-models", headers=a, json={"name": "x; rm -rf /"}).status_code, 422)
                self.assertEqual(client.post("/api/settings/chat-models", headers=a, json={"name": "evil.host/a/b:1"}).status_code, 422)
                self.assertEqual(client.post("/api/settings/image-models", headers=a, json={"name": "eigen/beeldmodel"}).status_code, 409)
                self.assertEqual(client.post("/api/settings/image-models", headers=a, json={"name": "zonder-eigenaar"}).status_code, 422)
                img = client.post("/api/settings/image-models", headers=b, json={"name": "nog/een-model"})
                self.assertEqual((img.status_code, img.json()["kind"]), (202, "image_model"))
                self.assertEqual(client.post("/api/settings/image-models", headers=a, json={"name": "nog/een-model"}).status_code, 409)
                self.assertEqual(client.post("/api/settings/image-models", json={"name": "a/b"}).status_code, 401)
                self.assertEqual(client.get("/api/settings").status_code, 401)
            finally:
                for h in headers:
                    client.delete("/auth/me", headers=h)


if __name__ == "__main__":
    unittest.main()
