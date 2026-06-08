#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "jinja2>=3.1",
# ]
# ///
"""Generate a Guardian top stories EPUB file."""

from __future__ import annotations

import argparse
import base64
import json
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from jinja2 import Environment, FileSystemLoader, select_autoescape

from guardian import SectionBrief, fetch_guardian_sections


DEFAULT_AUTHOR = "Kindle News"
RESEND_API_URL = "https://api.resend.com/emails"
RESEND_FROM = "kjleftin@kjleftin.com"
RESEND_USER_AGENT = "my-news-kindle-app/1.0"
TEMPLATE_DIR = Path(__file__).parent / "templates"
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Chapter:
    id: str
    filename: str
    number: int
    section: SectionBrief


def epub_info(filename: str, *, compress: bool = True) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(filename)
    info.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    info.external_attr = 0o644 << 16
    return info


def load_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


def require_env_value(values: dict[str, str], key: str, env_path: Path) -> str:
    value = values.get(key)
    if not value:
        raise SystemExit(f"Missing {key} in {env_path}")
    return value


def require_guardian_api_key(env_path: Path) -> str:
    values = load_dotenv(env_path)
    return require_env_value(values, "GUARDIAN_API_KEY", env_path)


def ordinal_day(day: int) -> str:
    if 10 <= day % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def news_brief_title(now: datetime | None = None) -> str:
    brief_date = now or datetime.now().astimezone()
    weekday = brief_date.strftime("%A")
    month = brief_date.strftime("%b.")
    day = ordinal_day(brief_date.day)
    year = brief_date.year
    return f"News Brief: {weekday}, {month} {day} {year}."


def chapters_for_sections(sections: list[SectionBrief]) -> list[Chapter]:
    return [
        Chapter(
            id=f"chapter-{index}",
            filename=f"chapter-{index}.xhtml",
            number=index,
            section=section,
        )
        for index, section in enumerate(sections, start=1)
    ]


def render_templates(
    title: str,
    author: str,
    sections: list[SectionBrief],
) -> dict[str, str]:
    chapters = chapters_for_sections(sections)
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=select_autoescape(
            enabled_extensions=("xml", "xhtml", "opf", "j2"),
            default_for_string=True,
        ),
    )
    context = {
        "author": author,
        "chapters": chapters,
        "identifier": f"urn:uuid:{uuid.uuid4()}",
        "modified": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "title": title,
    }
    documents = {
        "META-INF/container.xml": env.get_template("container.xml.j2").render(),
        "OEBPS/content.opf": env.get_template("content.opf.j2").render(context),
        "OEBPS/nav.xhtml": env.get_template("nav.xhtml.j2").render(context),
    }
    chapter_template = env.get_template("chapter.xhtml.j2")
    for chapter in chapters:
        documents[f"OEBPS/{chapter.filename}"] = chapter_template.render(
            context | {"chapter": chapter}
        )
    return documents


def build_epub(
    output_path: Path,
    title: str,
    author: str,
    sections: list[SectionBrief],
) -> None:
    documents = render_templates(title, author, sections)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w") as epub:
        epub.writestr(epub_info("mimetype", compress=False), "application/epub+zip")
        for filename, content in documents.items():
            epub.writestr(epub_info(filename), content)


def send_to_kindle(epub_path: Path, env_path: Path, title: str) -> None:
    values = load_dotenv(env_path)
    kindle_email = require_env_value(values, "KINDLE_EMAIL", env_path)
    resend_api_key = require_env_value(values, "RESEND_API_KEY", env_path)
    payload = {
        "from": RESEND_FROM,
        "to": [kindle_email],
        "subject": title,
        "text": "Attached is today's Kindle News brief.",
        "attachments": [
            {
                "filename": epub_path.name,
                "content": base64.b64encode(epub_path.read_bytes()).decode("ascii"),
            }
        ],
    }
    request = Request(
        RESEND_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {resend_api_key}",
            "Content-Type": "application/json",
            "User-Agent": RESEND_USER_AGENT,
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=30) as response:
            json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Resend API returned HTTP {error.code}: {detail}") from error
    except URLError as error:
        raise SystemExit(f"Could not reach Resend API: {error.reason}") from error


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("hello-world.epub"),
        help="Path for the generated EPUB file.",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=PROJECT_ROOT / ".env",
        help="Path to the .env file containing GUARDIAN_API_KEY.",
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=5,
        help="Number of Guardian stories to include per section.",
    )
    parser.add_argument(
        "--send",
        action="store_true",
        help="Send the generated EPUB to KINDLE_EMAIL from the .env file.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.page_size < 1:
        raise SystemExit("--page-size must be at least 1")
    api_key = require_guardian_api_key(args.env_file)
    sections = fetch_guardian_sections(api_key, args.page_size)
    title = news_brief_title()
    build_epub(args.output, title, DEFAULT_AUTHOR, sections)
    print(f"Created {args.output}")
    if args.send:
        send_to_kindle(args.output, args.env_file, title)
        print("Sent EPUB to KINDLE_EMAIL")


if __name__ == "__main__":
    main()
