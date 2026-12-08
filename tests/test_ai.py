"""Check voor de AI-routes zonder node. Draai vanuit de repo-map met: python -m tests.test_ai"""
import os
import tempfile

os.environ["INFERENCE_HOSTS"] = "10.0.0.5"
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "app.db")
os.environ["PORTFOLIO_DIR"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient

from app import app
from app.util import litesqldb as db, trainer

client = TestClient(app)  # zonder "with": de scheduler draait hier niet, taken blijven in de wachtrij
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def upload(title, data=PNG):
    return client.post("/api/portfolio", data={"title": title, "medium": "Acryl", "tags": ["blauw"]},
                       files={"image": ("x", data)}).json()


works = [upload(f"Werk {i}") for i in range(3)]
gif = upload("Gif", b"GIF89a" + b"0" * 32)
ids = [w["id"] for w in works]

# Trainen: validatie, daarna meteen een taak in de wachtrij
assert client.post("/api/trainings", json={"name": "S", "work_ids": ids[:2]}).status_code == 422  # te weinig
assert client.post("/api/trainings", json={"name": "S", "work_ids": ids + [gif["id"]]}).status_code == 422  # gif
assert client.post("/api/trainings", json={"name": "S", "work_ids": ids[:2] + ["f" * 32]}).status_code == 404
r = client.post("/api/trainings", json={"name": " Blauw ", "work_ids": ids})
train = r.json()
assert r.status_code == 201 and (train["kind"], train["status"], train["queue_position"]) == ("train", "queued", 0), r.text
assert train["payload"] == {"name": "Blauw", "work_ids": ids}  # paden en captions blijven intern
[queued] = db.tasks("queued")
assert [c for _, c in queued["payload"]["items"]] == ["Werk 0. blauw", "Werk 1. blauw", "Werk 2. blauw"]
assert all(os.path.isfile(p) for p, _ in queued["payload"]["items"])

# Genereren: seed meteen gekozen, taak achter de training
lora = db.add_lora("testuser", "Blauw", "b" * 64, trainer.BASE_MODEL, "artlab123456")
other = db.add_lora("iemand", "Niet van jou", "c" * 64, trainer.BASE_MODEL, "artlabffffff")
assert client.post("/api/generations", json={"lora_id": other, "prompt": "kat"}).status_code == 404
r = client.post("/api/generations", json={"lora_id": lora, "prompt": " een kat ", "seed": 7})
g = r.json()
assert r.status_code == 202 and g["payload"] == {"lora_id": lora, "prompt": "een kat", "seed": 7}, r.text
assert g["queue_position"] == 1
assert isinstance(client.post("/api/generations", json={"lora_id": lora, "prompt": "x"}).json()["payload"]["seed"], int)

# Chat: de gekozen werken staan in de system-prompt, de taak wacht achter de rest
r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Meer contrast?"}], "work_ids": ids[:1]})
assert r.status_code == 202 and r.json()["queue_position"] == 3 and "messages" not in r.json()["payload"], r.text
msgs = db.tasks("queued")[-1]["payload"]["messages"]
assert msgs[0]["role"] == "system" and '"Werk 0". Acryl' in msgs[0]["content"] and "blauw" in msgs[0]["content"]
assert msgs[1:] == [{"role": "user", "content": "Meer contrast?"}]
assert client.post("/api/chat", json={"messages": [{"role": "system", "content": "x"}]}).status_code == 422

# Wachtrij: lijst, annuleren, niet annuleren als hij al loopt
listed = client.get("/api/tasks").json()
assert [t["kind"] for t in listed] == ["train", "generate", "generate", "chat"]
assert client.delete(f"/api/tasks/{g['id']}").status_code == 204
assert [t["queue_position"] for t in client.get("/api/tasks").json()] == [0, 1, 2]  # iedereen schuift op
db.claim_task(train["id"], "http://10.0.0.5")
assert client.delete(f"/api/tasks/{train['id']}").status_code == 409
assert client.delete("/api/tasks/9999").status_code == 404

# Hernoemen: oude beelden houden hun naam en versie
gen = {"id": "a" * 32, "prompt": "kat", "seed": 1, "base_model": trainer.BASE_MODEL, "lora_id": lora,
       "lora_name": "Blauw", "lora_sha256": "b" * 64, "image": "/api/portfolio/images/" + "a" * 32 + ".png", "date": "2026"}
db.add_generation("testuser", gen)
assert client.patch(f"/api/loras/{lora}", json={"name": "Donkerblauw"}).json()["name"] == "Donkerblauw"
assert client.patch(f"/api/loras/{other}", json={"name": "x"}).status_code == 404
assert [x["lora_name"] for x in client.get("/api/generations").json()] == ["Blauw"]
assert client.delete(f"/api/generations/{gen['id']}").status_code == 204
print("ok")
