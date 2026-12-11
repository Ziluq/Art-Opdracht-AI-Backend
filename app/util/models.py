"""Een taalmodel toevoegen vanuit Instellingen, als taak in de wachtrij (app.util.scheduler).

Elke student mag een taalmodel toevoegen; daarna staat het voor iedereen in de lijst. De lijst zelf is wat er op
de nodes staat (ollama.chat_models). Eigen Ollama-opties per model staan in store.custom_models("chat").
Beeldmodellen toevoegen is alleen een databaserij (routes/ai.py, trainer.image_models): de beeldserver downloadt zelf.
"""

from app.util import store
from app.util.inference import ollama
from app.util.trainer import TaskFailed


async def add_chat_model(task, node):
    # shortcut: alleen op de node die de taak draait; met meer Ollama-nodes moet hij op elke node komen.
    name = task["payload"]["name"]
    had = name in map(ollama._tag, await ollama.models(node))
    last = 0.0

    def progress(p):
        nonlocal last
        if abs(p - last) >= 0.02:  # niet bij elke regel van Ollama naar de database
            store.update_task(task["id"], progress=p)
            last = p

    error = await ollama.pull(node, name, progress)
    if error and "does not exist" in error:
        raise TaskFailed(f"Ollama kent {name} niet. Kijk op ollama.com/library of de naam klopt.")
    if error:
        raise TaskFailed(f"Ollama kon {name} niet downloaden ({error}).")
    if not await ollama.suitable(node, name):
        if not had:  # wat er al stond, laten we staan
            await ollama.delete(node, name)
        raise TaskFailed(f"{name} kan geen beelden zien of geen tools aanroepen, dus je sparringpartner kan er "
                         "niet mee werken." + ("" if had else " Het is weer verwijderd."))
    return {"model": name}
