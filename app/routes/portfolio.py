"""Portfolio: werken uploaden en ophalen.

Gegevens in Postgres (app.util.store, tabel works), afbeeldingen op schijf:
    <PORTFOLIO_DIR>/<user_id>/images/<id>.<ext>
Elke route werkt alleen met de werken van de ingelogde gebruiker (app.util.users.current_user), ook de
afbeeldingen: die komen uit de map van die gebruiker (token mag daar ook als ?token=, voor <img>).
"""
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, UploadFile
from fastapi.responses import FileResponse

from app.util import store
from app.util.users import current_user, image_user

PORTFOLIO_DIR = FilePath(os.getenv("PORTFOLIO_DIR", "data/portfolio"))
MAX_IMAGE_SIZE = 12 * 1024 * 1024

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])
User = Annotated[int, Depends(current_user)]


def user_dir(user_id: int) -> FilePath:
    # De user-ID wordt een mapnaam: nooit iets dat uit de map kan stappen.
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(user_id)):
        raise ValueError(f"ongeldige user-ID voor een map: {user_id!r}")
    return PORTFOLIO_DIR / str(user_id)


def image_extension(data: bytes) -> str | None:
    """Type uit de inhoud halen: de content-type van de client is niet te vertrouwen."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:12] in (b"ftypavif", b"ftypavis"):
        return "avif"
    return None


@router.get("")
def list_works(user_id: User):
    return store.list_works(user_id)


@router.get("/images/{name}")
def get_image(user_id: Annotated[int, Depends(image_user)], name: Annotated[str, Path(pattern=r"^[0-9a-f]{32}\.(jpg|png|gif|webp|avif)$")]):
    path = user_dir(user_id) / "images" / name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@router.delete("/{work_id}", status_code=204)
def remove_work(user_id: User, work_id: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]):
    image = store.delete_work(user_id, work_id)
    if image is None:
        raise HTTPException(404, "Dit werk bestaat niet meer.")
    # Rij eerst weg: list_works toont nooit een werk zonder afbeelding.
    (user_dir(user_id) / "images" / image.rsplit("/", 1)[1]).unlink(missing_ok=True)


@router.post("", status_code=201)
async def add_work(
    user_id: User,
    image: Annotated[UploadFile, File()],
    title: Annotated[str, Form(max_length=80)] = "",
    medium: Annotated[str, Form(max_length=48)] = "",
    description: Annotated[str, Form(max_length=800)] = "",
    tags: Annotated[list[str], Form()] = [],
):
    data = await image.read(MAX_IMAGE_SIZE + 1)
    if len(data) > MAX_IMAGE_SIZE:
        raise HTTPException(413, "Kies een afbeelding van maximaal 12 MB.")
    extension = image_extension(data)
    if not extension:
        raise HTTPException(415, "Kies een JPG, PNG, WebP, GIF of AVIF.")

    work_id = uuid.uuid4().hex
    folder = user_dir(user_id)
    (folder / "images").mkdir(parents=True, exist_ok=True)
    (folder / "images" / f"{work_id}.{extension}").write_bytes(data)
    work = {
        "id": work_id,
        # Titel is optioneel (massaal uploaden): dan de bestandsnaam, zodat de sparringpartner ernaar kan verwijzen.
        "title": title.strip() or FilePath(image.filename or "").stem.strip()[:80] or "Naamloos werk",
        "medium": medium.strip(),
        "description": description.strip(),
        "tags": list(dict.fromkeys(t.strip()[:40] for t in tags if t.strip()))[:6],
        "date": datetime.now(timezone.utc).isoformat(),
        "image": f"/api/portfolio/images/{work_id}.{extension}",
    }
    # Rij als laatste schrijven: list_works ziet nooit een werk zonder afbeelding.
    store.add_work(user_id, work)
    return work
