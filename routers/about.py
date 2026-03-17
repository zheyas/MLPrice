from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
import markdown
import os

router = APIRouter(tags=["about"])
templates = Jinja2Templates(directory="templates")


@router.get("/about", response_class=templates.TemplateResponse)
async def about_page(request: Request):
    # Читаем README.md
    readme_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "README.md")

    try:
        with open(readme_path, "r", encoding="utf-8") as f:
            readme_content = f.read()

        # Конвертируем Markdown в HTML
        html_content = markdown.markdown(
            readme_content,
            extensions=['fenced_code', 'codehilite', 'tables']
        )
    except FileNotFoundError:
        html_content = "<p>README.md не найден</p>"

    return templates.TemplateResponse(
        "about.html",
        {
            "request": request,
            "content": html_content
        }
    )