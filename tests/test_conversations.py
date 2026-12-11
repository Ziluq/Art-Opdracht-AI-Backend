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
IMAGES = [{"id": trainer.SD15, "label": "Stable Diffusion 1.5"}, {"id": "Qwen/Qwen-Image-2.1", "label": "Qwen-Image 2.1"},
          {"id": "Tongyi-MAI/Z-Image-Turbo", "label": "Z-Image Turbo"}]
QWEN = "Qwen/Qwen-Image-2.1"


class ConversationsTest(unittest.TestCase):
    def test_privé_verwijderbaar_en_modelkeuze_per_student(self):
        with (
            patch("app.scheduler.run", new=AsyncMock()),
            patch("app.routes.ai._chat_models", new=AsyncMock(return_value=MODELS)),
            TestClient(app) as client,
        ):
            headers = []
            for _ in range(2):
                name = f"test_{uuid4().hex[:20]}"
                client.post("/auth/register", json={"username": name, "password": PASSWORD})
                token = client.post("/auth/login", json={"username": name, "password": PASSWORD}).json()
                headers.append({"Authorization": "Bearer " + token["access_token"]})
            a, b = headers
            original = store.system_prompt()  # de echte database: na de test terugzetten
            store.set_system_prompt(None)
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
                fixed = [{"id": m["id"], "label": m["label"]} for m in start.pop("image_models") if m["builtin"]]
                self.assertEqual(fixed, IMAGES)
                for key in ("chat_options", "image_archs"):  # getest in tests.test_model_settings
                    start.pop(key)
                self.assertEqual(start, {"chat_model": None, "default_chat_model": sparring.CHAT_MODEL,
                                         "chat_models": MODELS, "image_model": None,
                                         "default_chat_options": sparring.OPTIONS,
                                         "default_image_model": trainer.BASE_MODEL,
                                         "system_prompt": None, "default_system_prompt": sparring.SYSTEM})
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
                saved = client.put("/api/settings", headers=a, json={"image_model": QWEN}).json()
                self.assertEqual((saved["image_model"], saved["chat_model"]), (QWEN, "qwen3-vl:2b"))
                self.assertIsNone(client.get("/api/settings", headers=b).json()["image_model"])
                self.assertEqual(client.put("/api/settings", headers=a, json={"image_model": "niet/hier"}).status_code, 422)
                self.assertEqual(client.get("/api/settings", headers=a).json()["image_model"], QWEN)
                # Een nieuwe training legt het gekozen beeldmodel vast.
                user_a = client.get("/auth/me", headers=a).json()["id"]
                self.assertEqual(trainer.chosen_model(user_a), QWEN)
                store.set_image_model(user_a, "oud/model-van-v17")  # oude keuze buiten de lijst: de standaard
                self.assertEqual(trainer.chosen_model(user_a), trainer.BASE_MODEL)

                # Systeemprompt: voor iedereen tegelijk; leeg, null of gelijk aan de standaard = terug naar de standaard.
                saved = client.put("/api/settings", headers=a, json={"system_prompt": "  Wees kort.  "}).json()
                self.assertEqual((saved["system_prompt"], saved["chat_model"]), ("Wees kort.", "qwen3-vl:2b"))
                self.assertEqual(client.get("/api/settings", headers=b).json()["system_prompt"], "Wees kort.")
                self.assertEqual(client.put("/api/settings", headers=a, json={"image_model": None}).json()["system_prompt"],
                                 "Wees kort.")  # ander veld opslaan laat de prompt staan
                self.assertIsNone(client.put("/api/settings", headers=b, json={"system_prompt": None}).json()["system_prompt"])
                for same in ("", "   ", sparring.SYSTEM):
                    client.put("/api/settings", headers=a, json={"system_prompt": "x"})
                    self.assertIsNone(client.put("/api/settings", headers=a, json={"system_prompt": same}).json()["system_prompt"])
                too_long = client.put("/api/settings", headers=a, json={"system_prompt": "x" * 20001})
                self.assertEqual(too_long.status_code, 422)

                # Model toevoegen: een taak in de wachtrij; wat er al is of al komt geeft 409, rare namen 422.
                added = client.post("/api/settings/chat-models", headers=a, json={"name": "nieuw-model"})
                self.assertEqual(added.status_code, 202)
                self.assertEqual((added.json()["kind"], added.json()["payload"]), ("chat_model", {"name": "nieuw-model:latest"}))
                self.assertEqual(client.post("/api/settings/chat-models", headers=b, json={"name": "nieuw-model:latest"}).status_code, 409)
                self.assertEqual(client.post("/api/settings/chat-models", headers=a, json={"name": "qwen3-vl:2b"}).status_code, 409)
                self.assertEqual(client.post("/api/settings/chat-models", headers=a, json={"name": "x; rm -rf /"}).status_code, 422)
                self.assertEqual(client.post("/api/settings/chat-models", headers=a, json={"name": "evil.host/a/b:1"}).status_code, 422)
                # Beeldmodel toevoegen zonder de verplichte velden: geweigerd (de rest in tests.test_model_settings).
                self.assertEqual(client.post("/api/settings/image-models", headers=a, json={"name": "nog/een-model"}).status_code, 422)
                self.assertEqual(client.get("/api/settings").status_code, 401)

                # Servers: status van de laatste check, de lopende taak, en modellen alleen van wat aan stond.
                hosts = ["http://10.9.9.1", "http://10.9.9.2"]
                checks = [{"host": hosts[0], "imagegen": True, "ollama": True, "toolkit": False, "checked_at": "2026-12-01T13:00:00Z"},
                          {"host": hosts[1], "imagegen": False, "ollama": False, "toolkit": False, "checked_at": "2026-12-01T13:00:00Z"}]
                chat_models = AsyncMock(return_value=["qwen3-vl:4b", "a:1b"])
                with (
                    patch("app.routes.ai.imagegen.HOSTS", hosts), patch("app.routes.ai.imagegen.NODES", range(2)),
                    patch("app.routes.ai.store.services", return_value=checks),
                    patch("app.routes.ai.store.tasks", return_value=[{"host": hosts[0], "kind": "train"}]),
                    patch("app.routes.ai.ollama.models", new=chat_models),
                    patch("app.routes.ai.imagegen.models", new=AsyncMock(return_value=[trainer.SD15])),
                ):
                    one, two = client.get("/api/servers", headers=a).json()
                self.assertEqual(one, {"host": hosts[0], "checked_at": "2026-12-01T13:00:00Z", "imagegen": True,
                                       "ollama": True, "toolkit": False, "task": "train",
                                       "chat_models": ["a:1b", "qwen3-vl:4b"], "image_models": [trainer.SD15]})
                self.assertEqual((two["task"], two["chat_models"], two["image_models"], two["ollama"]), (None, [], [], False))
                chat_models.assert_awaited_once_with(0)  # host 2 stond uit: niet gevraagd
                self.assertEqual(client.get("/api/servers").status_code, 401)
            finally:
                store.set_system_prompt(original)
                for h in headers:
                    client.delete("/auth/me", headers=h)


class PruneTasksTest(unittest.TestCase):
    def test_oude_mislukte_taken_gaan_ook_weg(self):
        # Een mislukte chat van een verwijderd gesprek, of waar de student opnieuw vroeg i.p.v. "Probeer opnieuw",
        # ruimt niemand op: die bleef voor altijd in GET /api/tasks.
        with patch("app.scheduler.run", new=AsyncMock()), TestClient(app):
            db = app.state.database
            user = db.create_account(f"test_{uuid4().hex[:20]}", PASSWORD)["id"]
            try:
                ids = {}
                for name, status, age in [("oud_mislukt", "error", "2 days"), ("oud_klaar", "done", "2 days"),
                                          ("net_mislukt", "error", "1 hour"), ("wacht", "queued", None)]:
                    ids[name] = store.add_task(user, "chat", {})
                    if age:
                        with db.connect() as conn:
                            conn.execute("UPDATE tasks SET status = %s, finished_at = CURRENT_TIMESTAMP - %s::interval"
                                         " WHERE id = %s", (status, age, ids[name]))
                store.prune_tasks()
                left = {t["id"] for t in store.user_tasks(user)} | {t["id"] for t in store.tasks("queued")}
                self.assertEqual({n for n, i in ids.items() if i in left}, {"net_mislukt", "wacht"})
            finally:
                with db.connect() as conn:
                    conn.execute("DELETE FROM users WHERE id = %s", (user,))


if __name__ == "__main__":
    unittest.main()
