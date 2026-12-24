"""The Jinja2 environment, shared by the page routes and the 404 handler in main.py."""
from pathlib import Path
from typing import Any

from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from jinja2.runtime import Context

templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")


@pass_context
def path_for(context: Context, name: str, /, **params: Any) -> str:
    """url_for without the scheme and host.

    Railway ends HTTPS at its proxy, so url_for can build http:// links there, and
    browsers block http:// stylesheets and scripts on an https:// page.
    """
    return str(context["request"].app.url_path_for(name, **params))


templates.env.globals["path_for"] = path_for
