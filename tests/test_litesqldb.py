"""Check voor de SQLite-opslag. Draai vanuit de repo-map met: python -m tests.test_litesqldb"""
import os
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "app.db")

import sqlite3
old = sqlite3.connect(os.environ["DB_PATH"])  # database van vóór de wachtrij, met een lopende en een klare training
old.execute("CREATE TABLE training_jobs (id INTEGER PRIMARY KEY, host TEXT NOT NULL, job_id TEXT NOT NULL,"
            " user_id TEXT NOT NULL, name TEXT NOT NULL, dataset TEXT NOT NULL, work_ids TEXT NOT NULL,"
            " status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0, error TEXT, info TEXT, lora_sha256 TEXT,"
            " lora_id INTEGER, started_at TEXT NOT NULL, UNIQUE (host, job_id))")
old.executemany("INSERT INTO training_jobs (host, job_id, user_id, name, dataset, work_ids, status, progress, started_at)"
                " VALUES ('http://h0', ?, 'old', ?, 'ds', '[\"w1\"]', ?, ?, '2026')",
                [("loopt", "Loopt", "running", 0.3), ("klaar", "Klaar", "completed", 1.0)])
old.commit(); old.close()

from app.util import litesqldb as db

[t] = db.tasks("running")  # alleen de lopende training is overgenomen
assert (t["kind"], t["host"], t["progress"], t["payload"]) == (
    "train", "http://h0", 0.3, {"name": "Loopt", "work_ids": ["w1"], "job_id": "loopt", "dataset": "ds"}), t
assert len(db.tasks("running")) == 1  # nog een verbinding: niet dubbel overgenomen
db._run("DELETE FROM tasks")

# LoRA's: het bestand mag pas weg als geen rij er nog naar verwijst
a = db.add_lora("s1", "Stijl A", "f" * 64, "sd15", "skw", "ds1")
b = db.add_lora("s2", "Kopie", "f" * 64, "sd15", "skw")
assert [r["name"] for r in db.loras("s1")] == ["Stijl A"]
assert db.get_lora("s1", a)["base_model"] == "sd15"
assert db.get_lora("s2", a) is None  # niet van s2
assert db.delete_lora("s2", a) is False and db.get_lora("s1", a)  # s2 kan hem niet weghalen
assert db.delete_lora("s1", a) is False  # s2 gebruikt hetzelfde bestand nog
assert db.delete_lora("s2", b) is True
assert db.delete_lora("s2", b) is False and db.get_lora("s2", b) is None

# Services: upsert per host
db.save_services({"http://h1": {"imagegen": True, "ollama": False, "toolkit": True}})
db.save_services({"http://h1": {"imagegen": True, "ollama": True, "toolkit": False}})
[s] = db.services()
assert (s["host"], s["ollama"], s["toolkit"]) == ("http://h1", True, False), s

# Hernoemen: alleen de eigenaar
c = db.add_lora("s1", "Oud", "c" * 64, "qwen", "artlab1")
assert db.rename_lora("s2", c, "Gekaapt") is False and db.get_lora("s1", c)["name"] == "Oud"
assert db.rename_lora("s1", c, "Nieuw") is True and db.get_lora("s1", c)["name"] == "Nieuw"

# Wachtrij: volgorde over soorten en gebruikers heen
t1 = db.add_task("s1", "train", {"name": "stijl"})
t2 = db.add_task("s2", "generate", {"prompt": "kat"})
t3 = db.add_task("s1", "chat", {"messages": []})
assert [t["queue_position"] for t in db.tasks("queued")] == [0, 1, 2]
assert db.claim_task(t1, "http://h1") is True and db.claim_task(t1, "http://h2") is False  # maar één keer
assert [t["queue_position"] for t in db.tasks("queued")] == [0, 1]  # t2 schuift op
[run] = db.tasks("running")
assert (run["id"], run["host"], run["queue_position"]) == (t1, "http://h1", None)
db.update_task(t1, progress=0.4, info="Training", payload={"name": "stijl", "job_id": "j1"})
assert db.tasks("running")[0]["payload"]["job_id"] == "j1"
assert db.delete_task("s1", t1) is False  # draait
assert db.delete_task("s2", t3) is None  # niet van s2
assert db.delete_task("s1", t3) is True and [t["id"] for t in db.tasks("queued")] == [t2]  # geannuleerd
db.update_task(t1, status="done", result={"lora_id": 7}, progress=1.0)
mine = db.user_tasks("s1")
assert [(t["id"], t["status"], t["result"]) for t in mine] == [(t1, "done", {"lora_id": 7})]  # net klaar: zichtbaar
db._run("UPDATE tasks SET finished_at = '2000-01-01' WHERE id = ?", t1)
assert db.user_tasks("s1") == []  # lang geleden klaar: niet meer in de lijst
db.update_task(t2, status="error", error="kapot")
db._run("UPDATE tasks SET finished_at = '2000-01-01' WHERE id = ?", t2)
assert db.user_tasks("s2")[0]["error"] == "kapot"  # mislukt blijft zichtbaar tot de gebruiker hem weghaalt
db.prune_tasks()
assert db.user_tasks("s1") == [] and len(db.user_tasks("s2")) == 1  # oude klare weg, fout blijft

# Gegenereerde beelden: metadata per gebruiker
g = {"id": "a" * 32, "prompt": "een kat", "seed": 42, "base_model": "Qwen/Qwen-Image-2.1", "lora_id": c,
     "lora_name": "Nieuw", "lora_sha256": "c" * 64, "image": "/api/portfolio/images/" + "a" * 32 + ".png", "date": "2026"}
db.add_generation("s1", g)
assert db.list_generations("s1") == [g] and db.list_generations("s2") == []
assert db.delete_generation("s2", g["id"]) is None
assert db.delete_generation("s1", g["id"]) == g["image"] and db.list_generations("s1") == []
print("ok")
