"""De GPU-wachtrij (app.util.scheduler): wie krijgt welke taak, en wat gebeurt er na een herstart.
Nep-store die zich gedraagt als de tasks-tabel. Geen GPU of database nodig.

Draaien: python -m unittest tests.test_queue
"""

import unittest
from unittest.mock import patch

from app.util import scheduler
from app.util.inference import imagegen

A, B = "http://node-a", "http://node-b"
CHAT = {"imagegen": True, "ollama": True, "toolkit": False}
TRAIN = {"imagegen": False, "ollama": False, "toolkit": True}


class Tasks:
    """Rijen uit tasks; claim_task lukt maar één keer per taak, net als de UPDATE ... WHERE status = 'queued'."""

    def __init__(self, *rows):
        self.rows = [{"payload": {}, "host": None, **r} for r in rows]

    def tasks(self, status):
        return [dict(r) for r in self.rows if r["status"] == status]

    def claim_task(self, id, host):
        row = next(r for r in self.rows if r["id"] == id)
        if row["status"] != "queued":
            return False
        row.update(status="running", host=host)
        return True

    def update_task(self, id, **fields):
        next(r for r in self.rows if r["id"] == id).update(fields)

    def status(self, id):
        return next(r for r in self.rows if r["id"] == id)["status"]


class QueueTest(unittest.TestCase):
    def run_with(self, db, call):
        spawned = []
        scheduler._preparing.clear()
        with (
            patch.object(imagegen, "HOSTS", [A, B]),
            patch.object(scheduler.store, "tasks", db.tasks),
            patch.object(scheduler.store, "claim_task", db.claim_task),
            patch.object(scheduler.store, "update_task", db.update_task),
            patch.object(scheduler, "_spawn", lambda task, node: spawned.append((task["id"], node))),
        ):
            call()
        return spawned

    def test_elke_vrije_node_krijgt_een_andere_taak_oudste_eerst(self):
        db = Tasks(*({"id": i, "kind": "chat", "status": "queued"} for i in (1, 2, 3)))
        spawned = self.run_with(db, lambda: scheduler.tick({A: CHAT, B: CHAT}))
        self.assertEqual(spawned, [(1, 0), (2, 1)])
        self.assertEqual(db.status(3), "queued")

    def test_bezette_node_en_node_zonder_de_service_krijgen_niets(self):
        db = Tasks({"id": 1, "kind": "chat", "status": "running", "host": A},
                   {"id": 2, "kind": "train", "status": "queued"}, {"id": 3, "kind": "chat", "status": "queued"})
        # A is bezig; B heeft geen toolkit, dus de training (oudste) wacht en B neemt de chat.
        spawned = self.run_with(db, lambda: scheduler.tick({A: CHAT, B: CHAT}))
        self.assertEqual(spawned, [(3, 1)])
        self.assertEqual(db.status(2), "queued")

    def test_herstart_chat_terug_in_de_wachtrij_training_verder_volgen(self):
        db = Tasks({"id": 1, "kind": "chat", "status": "running", "host": A},
                   {"id": 2, "kind": "train", "status": "running", "host": B, "payload": {"job_id": "j"}},
                   {"id": 3, "kind": "train", "status": "running", "host": A},  # gecrasht vóór de start
                   {"id": 4, "kind": "image", "status": "queued"})  # taaksoort bestaat niet meer
        spawned = self.run_with(db, scheduler.recover)
        self.assertEqual(spawned, [(2, 1)])
        self.assertEqual([db.status(i) for i in (1, 3, 4)], ["queued", "error", "error"])
        self.assertIsNone(db.rows[0]["host"])

    def test_training_op_een_node_die_weg_is_mislukt(self):
        db = Tasks({"id": 1, "kind": "train", "status": "running", "host": "http://weg", "payload": {"job_id": "j"}})
        self.assertEqual(self.run_with(db, scheduler.recover), [])
        self.assertEqual(db.status(1), "error")

    def test_trainingsnode_krijgt_de_training(self):
        db = Tasks({"id": 1, "kind": "chat", "status": "queued"}, {"id": 2, "kind": "train", "status": "queued"})
        self.assertEqual(self.run_with(db, lambda: scheduler.tick({A: TRAIN})), [(2, 0)])


if __name__ == "__main__":
    unittest.main()
