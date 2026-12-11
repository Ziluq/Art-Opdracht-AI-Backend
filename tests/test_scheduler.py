"""Check voor de wachtrij zonder nodes. Draai vanuit de repo-map met: python -m tests.test_scheduler"""
import asyncio
import os
import tempfile

os.environ["INFERENCE_HOSTS"] = "10.0.0.5,10.0.0.6"
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "app.db")

from app.util import litesqldb as db, scheduler, trainer
from app.util.inference import imagegen, ollama, toolkit

H1, H2 = imagegen.HOSTS
ALL = {"imagegen": True, "ollama": True, "toolkit": True}
calls = []
gate = asyncio.Event()  # houdt taken "bezig" tot de test ze loslaat


async def generate(node, model, prompt, loras=(), **params):
    calls.append(("generate", node, prompt, params["seed"]))
    await gate.wait()
    if prompt.endswith("kapot"):
        raise imagegen.InferenceError(500, "generation_failed", "")
    return [b"png"]


async def chat(node, model, messages, **extra):
    calls.append(("chat", node, model, extra))
    return " Probeer blauw. "


async def unload(node):
    calls.append(("unload", node))


imagegen.generate, ollama.chat = generate, chat
imagegen.unload = ollama.unload = unload
lora = db.add_lora("u", "Blauw", "b" * 64, trainer.BASE_MODEL, "artlab123456")
img_dir = tempfile.mkdtemp()


def gen(prompt, user="u"):
    return db.add_task(user, "generate", {"lora_id": lora, "prompt": prompt, "seed": 7, "image_dir": img_dir})


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


async def main():
    # Twee nodes, drie taken: elke node krijgt er één, de derde wacht
    a, b, c = gen("een"), gen("twee"), gen("drie")
    scheduler.tick({H1: ALL, H2: ALL})
    await settle()
    running = {t["id"]: t["host"] for t in db.tasks("running")}
    assert running == {a: H1, b: H2}, running
    assert [t["id"] for t in db.tasks("queued")] == [c]
    scheduler.tick({H1: ALL, H2: ALL})  # nog steeds bezet: niets nieuws
    await settle()
    assert len(db.tasks("running")) == 2

    gate.set()
    await settle()
    done = {t["id"]: t for t in db.user_tasks("u") if t["status"] == "done"}
    assert set(done) == {a, b}, done
    g = done[a]["result"]["generation"]
    assert (g["prompt"], g["seed"], g["lora_name"], g["base_model"]) == ("een", 7, "Blauw", trainer.BASE_MODEL)
    assert os.path.isfile(os.path.join(img_dir, g["id"] + ".png"))
    assert ("generate", 0, "artlab123456 een", 7) in calls and ("unload", 0) in calls  # Ollama eerst van de GPU

    # Node zonder ai-toolkit slaat de training over en pakt de volgende taak; de training wacht op H1
    scheduler.tick({H1: ALL, H2: ALL})  # c start
    await settle()
    train = db.add_task("u", "train", {"name": "S", "work_ids": [], "items": []})
    ask = db.add_task("u", "chat", {"messages": [{"role": "user", "content": "hoi"}]})
    db._run("UPDATE tasks SET status = 'done' WHERE id = ?", c)  # H1 en H2 weer vrij
    scheduler.tick({H1: {**ALL, "toolkit": False}, H2: {**ALL, "toolkit": False}})
    await settle()
    states = {t["id"]: t["status"] for t in db.user_tasks("u")}
    assert states[train] == "queued" and states[ask] == "done", states
    assert [t for t in db.user_tasks("u") if t["id"] == ask][0]["result"] == {"reply": "Probeer blauw."}
    assert ("chat", 0, scheduler.CHAT_MODEL, {"think": False}) in calls

    # Een training met minder dan 3 werken (verwijderd in de wachtrij) faalt met een leesbare melding
    scheduler.tick({H1: ALL})
    await settle()
    [t] = [t for t in db.user_tasks("u") if t["id"] == train]
    assert t["status"] == "error" and "minder dan 3" in t["error"], t

    # Een fout zet de taak op error en maakt de node vrij
    bad = gen("kapot")
    scheduler.tick({H1: ALL})
    await settle()
    [t] = [t for t in db.user_tasks("u") if t["id"] == bad]
    assert (t["status"], t["error"]) == ("error", "Het beeld kon niet worden gemaakt. Probeer het opnieuw."), t
    assert db.tasks("running") == []

    # Herstart: een lopend beeld gaat terug in de wachtrij, een training zonder job_id faalt
    again, broken = gen("opnieuw"), db.add_task("u", "train", {"name": "X", "work_ids": [], "items": []})
    db.claim_task(again, H1)
    db.claim_task(broken, H2)
    scheduler.recover()
    states = {t["id"]: t for t in db.user_tasks("u")}
    assert (states[again]["status"], states[again]["host"]) == ("queued", None)
    assert states[broken]["status"] == "error"


asyncio.run(main())

# Afronden van een training: LoRA-rij met basismodel en trigger uit de training, opruimen op de node
cleaned = []


async def download_lora(node, job_id):
    return {"sha256": "d" * 64, "base_model": trainer.BASE_MODEL, "trigger_word": "artlababc123"}


async def cleanup(node, name):
    cleaned.append(name)


toolkit.download_lora, toolkit.delete_job, toolkit.delete_dataset = download_lora, cleanup, cleanup
task = {"user_id": "v", "payload": {"name": "Mijn LoRA", "work_ids": ["w1", "w2", "w3"], "job_id": "j1", "dataset": "ds1"}}
lora_id = asyncio.run(trainer._finish(task, 0))
[row] = db.loras("v")
assert (row["id"], row["name"], row["trigger_word"], row["dataset_id"]) == (lora_id, "Mijn LoRA", "artlababc123", "w1,w2,w3")
assert cleaned == ["j1", "ds1"]
print("ok")
