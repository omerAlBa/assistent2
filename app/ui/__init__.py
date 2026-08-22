"""Web-Oberflaeche: HTMX und Jinja2, kein SPA."""

from pathlib import Path

from fastapi.templating import Jinja2Templates

VORLAGEN_PFAD = Path(__file__).parent / "templates"
STATISCH_PFAD = Path(__file__).parent / "static"

vorlagen = Jinja2Templates(directory=str(VORLAGEN_PFAD))
