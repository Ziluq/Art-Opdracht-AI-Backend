"""Portfolio: werken uploaden en ophalen.

Opslag op schijf, per gebruiker een eigen map:
    <PORTFOLIO_DIR>/<user_id>/<id>.json
    <PORTFOLIO_DIR>/<user_id>/images/<id>.<ext>
"""
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Path, UploadFile
from fastapi.responses import FileResponse

PORTFOLIO_DIR = FilePath(os.getenv("PORTFOLIO_DIR", "data/portfolio"))
MAX_IMAGE_SIZE = 12 * 1024 * 1024

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


def user_dir() -> FilePath:
    # ponytail: vaste testgebruiker tot er login is; dan komt de user-ID uit de sessie.
    return PORTFOLIO_DIR / "test"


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
def list_works():
    works = [json.loads(p.read_text("utf-8")) for p in user_dir().glob("*.json")]
    return sorted(works, key=lambda work: work["date"], reverse=True)


@router.get("/images/{name}")
def get_image(name: Annotated[str, Path(pattern=r"^[0-9a-f]{32}\.(jpg|png|gif|webp|avif)$")]):
    path = user_dir() / "images" / name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@router.post("", status_code=201)
async def add_work(
    title: Annotated[str, Form(min_length=1, max_length=80)],
    medium: Annotated[str, Form(min_length=1, max_length=48)],
    image: Annotated[UploadFile, File()],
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
    folder = user_dir()
    (folder / "images").mkdir(parents=True, exist_ok=True)
    (folder / "images" / f"{work_id}.{extension}").write_bytes(data)
    work = {
        "id": work_id,
        "title": title.strip(),
        "medium": medium.strip(),
        "description": description.strip(),
        "tags": list(dict.fromkeys(t.strip()[:40] for t in tags if t.strip()))[:6],
        "date": datetime.now(timezone.utc).isoformat(),
        "image": f"/api/portfolio/images/{work_id}.{extension}",
    }
    # JSON als laatste schrijven: list_works ziet nooit een werk zonder afbeelding.
    (folder / f"{work_id}.json").write_text(json.dumps(work, ensure_ascii=False), "utf-8")
    return work
