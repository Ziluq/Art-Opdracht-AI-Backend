"""Check voor de portfolio-upload. Draai vanuit de repo-map met: python -m tests.test_portfolio"""
import os
import tempfile

os.environ["PORTFOLIO_DIR"] = tempfile.mkdtemp()  # vóór de import van app
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "app.db")

from fastapi.testclient import TestClient

from app import app
from app.util import litesqldb
from app.util.users import current_user

client = TestClient(app)
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32

r = client.post(
    "/api/portfolio",
    data={"title": " Studie ", "medium": "Collage", "tags": ["Kleur", "Kleur", " Vorm "]},
    files={"image": ("a.png", PNG, "image/png")},
)
assert r.status_code == 201, r.text
work = r.json()
assert work["title"] == "Studie" and work["tags"] == ["Kleur", "Vorm"] and work["description"] == ""

assert client.get("/api/portfolio").json() == [work]
assert client.get(work["image"]).content == PNG
assert litesqldb.list_works("testuser") == [work]
assert litesqldb.list_works("iemand-anders") == []
# Geen bestanden buiten de images-map (backslash is op Windows een padscheiding)
assert client.get("/api/portfolio/images/..%5C" + work["id"] + ".png").status_code == 422

# HTML met een image/png-label moet geweigerd worden
r = client.post("/api/portfolio", data={"title": "x", "medium": "y"},
                files={"image": ("a.png", b"<html>", "image/png")})
assert r.status_code == 415, r.text
assert client.post("/api/portfolio", data={"medium": "y"},
                   files={"image": ("a.png", PNG, "image/png")}).status_code == 422  # titel ontbreekt
# Alleen titel + afbeelding is genoeg
r = client.post("/api/portfolio", data={"title": "Alleen titel"}, files={"image": ("a.png", PNG, "image/png")})
assert r.status_code == 201 and r.json()["medium"] == "" and r.json()["tags"] == [], r.text
assert len(client.get("/api/portfolio").json()) == 2

# Een andere gebruiker ziet, opent en verwijdert niets van "testuser"
app.dependency_overrides[current_user] = lambda: "anna"
assert client.get("/api/portfolio").json() == []
assert client.get(work["image"]).status_code == 404
assert client.delete("/api/portfolio/" + work["id"]).status_code == 404
r = client.post("/api/portfolio", data={"title": "Van Anna"}, files={"image": ("a.png", PNG, "image/png")})
assert r.status_code == 201
assert [w["title"] for w in client.get("/api/portfolio").json()] == ["Van Anna"]
assert os.path.isdir(os.path.join(os.environ["PORTFOLIO_DIR"], "anna", "images"))
del app.dependency_overrides[current_user]
assert len(client.get("/api/portfolio").json()) == 2  # die van testuser, niet die van Anna

# Verwijderen: rij en afbeelding weg, tweede keer 404
image_path = os.path.join(os.environ["PORTFOLIO_DIR"], "testuser", "images", work["image"].rsplit("/", 1)[1])
assert os.path.isfile(image_path)
assert client.delete("/api/portfolio/" + work["id"]).status_code == 204
assert not os.path.exists(image_path)
assert client.get(work["image"]).status_code == 404
assert work["id"] not in [w["id"] for w in client.get("/api/portfolio").json()]
assert client.delete("/api/portfolio/" + work["id"]).status_code == 404
assert client.delete("/api/portfolio/..%5Cx").status_code in (404, 422)

print("ok")
