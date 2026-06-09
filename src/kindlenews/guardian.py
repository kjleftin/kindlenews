"""Guardian Open Platform API helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo


GUARDIAN_CONTENT_API_URL = "https://content.guardianapis.com/search"
PACIFIC_TIME = ZoneInfo("America/Los_Angeles")
DEFAULT_SECTIONS = ("us-news", "world", "science", "technology", "money", "travel")
SECTION_TITLES = {
    "us-news": "US News",
    "world": "World",
    "science": "Science",
    "technology": "Technology",
    "money": "Money",
    "travel": "Travel",
}


@dataclass(frozen=True)
class Story:
    title: str
    url: str
    section: str
    published_at: str
    published_at_display: str
    byline: str
    summary: str
    paragraphs: list[str]


@dataclass(frozen=True)
class SectionBrief:
    id: str
    title: str
    stories: list[Story]


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if text:
            self.parts.append(text)

    def text(self) -> str:
        return " ".join(self.parts)


class ParagraphExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_paragraph = False
        self.current_parts: list[str] = []
        self.paragraphs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "p":
            self.in_paragraph = True
            self.current_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self.in_paragraph:
            paragraph = " ".join(self.current_parts).strip()
            if paragraph:
                self.paragraphs.append(paragraph)
            self.in_paragraph = False
            self.current_parts = []

    def handle_data(self, data: str) -> None:
        text = data.strip()
        if self.in_paragraph and text:
            self.current_parts.append(text)


def html_to_text(value: str) -> str:
    parser = TextExtractor()
    parser.feed(value)
    return parser.text()


def html_to_paragraphs(value: str) -> list[str]:
    parser = ParagraphExtractor()
    parser.feed(value)
    if parser.paragraphs:
        return parser.paragraphs

    text = html_to_text(value)
    return [text] if text else []


def format_guardian_timestamp(value: str) -> str:
    if not value:
        return ""

    try:
        published_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value

    pacific = published_at.astimezone(PACIFIC_TIME)
    month_day_year = pacific.strftime("%B %-d, %Y")
    time = pacific.strftime("%-I:%M%p")
    return f"{month_day_year} at {time}"


def story_from_result(result: dict[str, object]) -> Story:
    fields = result.get("fields")
    if not isinstance(fields, dict):
        fields = {}

    paragraphs = html_to_paragraphs(str(fields.get("body") or ""))
    title = str(fields.get("headline") or result.get("webTitle") or "Untitled story")
    published_at = str(result.get("webPublicationDate") or "")
    return Story(
        title=html_to_text(title),
        url=str(fields.get("shortUrl") or result.get("webUrl") or ""),
        section=str(result.get("sectionName") or ""),
        published_at=published_at,
        published_at_display=format_guardian_timestamp(published_at),
        byline=html_to_text(str(fields.get("byline") or "")),
        summary=html_to_text(str(fields.get("trailText") or "")),
        paragraphs=paragraphs,
    )


def fetch_section_stories(api_key: str, section: str, page_size: int) -> list[Story]:
    params = {
        "api-key": api_key,
        "order-by": "newest",
        "page-size": str(page_size),
        "section": section,
        "show-fields": "headline,trailText,byline,body,shortUrl",
        "type": "article",
    }
    url = f"{GUARDIAN_CONTENT_API_URL}?{urlencode(params)}"

    try:
        with urlopen(url, timeout=30) as response:
            payload = json.load(response)
    except HTTPError as error:
        raise SystemExit(f"Guardian API returned HTTP {error.code}") from error
    except URLError as error:
        raise SystemExit(f"Could not reach Guardian API: {error.reason}") from error

    api_response = payload.get("response", {})
    if api_response.get("status") != "ok":
        raise SystemExit(f"Guardian API response was not ok for section {section}")

    results = api_response.get("results", [])
    stories = [story_from_result(result) for result in results]
    if not stories:
        raise SystemExit(f"Guardian API returned no stories for section {section}")
    return stories


def fetch_guardian_stories(
    api_key: str,
    page_size: int,
    sections: tuple[str, ...] = DEFAULT_SECTIONS,
) -> list[Story]:
    stories: list[Story] = []
    for section in sections:
        stories.extend(fetch_section_stories(api_key, section, page_size))
    return stories


def fetch_guardian_sections(
    api_key: str,
    page_size: int,
    sections: tuple[str, ...] = DEFAULT_SECTIONS,
) -> list[SectionBrief]:
    return [
        SectionBrief(
            id=section,
            title=SECTION_TITLES.get(section, section),
            stories=fetch_section_stories(api_key, section, page_size),
        )
        for section in sections
    ]
