"""Modellen toevoegen vanuit Instellingen, als taak in de wachtrij (app.util.scheduler).

Elke student mag een model toevoegen; daarna staat het voor iedereen in de lijst. De lijsten zelf zijn wat er op
de nodes staat (ollama.chat_models en imagegen.models), dus er is geen eigen tabel.
"""

from app.util import store
from app.util.inference import imagegen, ollama
from app.util.trainer import TaskFailed

# Wat de beeldserver over een model zegt, in woorden voor de student.
IMAGE_ERRORS = {
    "model_not_found": "Hugging Face kent {} niet. Kijk of de naam klopt (eigenaar/naam).",
    "model_gated": "{} vraagt toegangsrechten op Hugging Face. Dat kan de GPU-server nu niet.",
    "model_unsupported": "{} is geen diffusers-model met safetensors, dus de beeldserver kan het niet laden.",
    "model_download_failed": "Downloaden van {} is mislukt. Probeer het opnieuw.",
    "model_load_failed": "{} is gedownload maar laadt niet op de GPU.",
    "gpu_out_of_memory": "{} past niet in het geheugen van de GPU.",
    "disk_full": "De schijf van de GPU-server is vol, dus {} past er niet meer bij.",
}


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


async def add_image_model(task, node):
    """Eén klein beeld maken: zo downloadt en controleert de beeldserver het model meteen."""
    name = task["payload"]["name"]
    await ollama.unload(node)  # de GPU vrij voor de beeldserver
    try:
        await imagegen.generate(node, name, "a small test image", size="256x256", steps=1)
    except imagegen.InferenceError as e:
        if e.code in IMAGE_ERRORS:
            raise TaskFailed(IMAGE_ERRORS[e.code].format(name)) from e
        raise
    return {"model": name}
