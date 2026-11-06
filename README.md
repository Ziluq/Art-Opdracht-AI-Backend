# Art-Opdracht-AI-Backend
Dit is de backend applicatie voor de Art opdracht van de Minor AI for society.

Minimal FastAPI starter with no custom routes or functions.

## Setup

Requires Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, activate the environment with `.venv\Scripts\activate`.

## Folders

/app voor de applicatie
/app/util voor dingen zoals de database handler en de api handler
/app/routes voor alle routes met de front end. 


## Run locally

```bash
uvicorn main:app --reload
```

The server runs at http://127.0.0.1:8000. Interactive API documentation is
available at http://127.0.0.1:8000/docs and http://127.0.0.1:8000/redoc.
The root URL returns 404 until a route is added.
