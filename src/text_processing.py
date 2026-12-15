import re
from bs4 import BeautifulSoup


def clean_html(html):
    """Convert HTML content into readable text."""

    soup = BeautifulSoup(html, "lxml")

    for element in soup([
        "script",
        "style",
        "nav",
        "footer",
        "header"
    ]):
        element.decompose()

    return soup.get_text(" ", strip=True)


def normalize_text(text):
    """Normalize whitespace and remove unnecessary characters."""

    if not isinstance(text, str):
        return ""

    text = text.replace("\xa0", " ")

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def extract_title(soup):
    """Extract the report title."""

    selectors = [
        "h1",
        "meta[property='og:title']",
        "title"
    ]

    for selector in selectors:

        element = soup.select_one(selector)

        if element:

            if element.name == "meta":
                value = element.get("content", "")
            else:
                value = element.get_text(" ", strip=True)

            if value:
                return normalize_text(value)

    return ""


def extract_publication_date(soup):
    """Extract a publication date from common metadata fields."""

    selectors = [
        "meta[property='article:published_time']",
        "meta[name='date']",
        "meta[name='DC.date']",
        "time[datetime]"
    ]

    for selector in selectors:

        element = soup.select_one(selector)

        if element:

            if element.name == "meta":
                value = element.get("content", "")
            else:
                value = element.get("datetime", "")

            if value:
                return value

    return ""


def extract_article_text(soup):
    """Extract the main article text."""

    article = soup.select_one("main")

    if article is None:
        article = soup.select_one("article")

    if article is None:
        article = soup.body

    if article is None:
        return ""

    for element in article([
        "script",
        "style",
        "nav",
        "footer",
        "header"
    ]):
        element.decompose()

    return normalize_text(
        article.get_text(" ", strip=True)
    )


def extract_candidates(title):
    """
    Extract possible disease and country labels from a title.

    These are candidates, not verified classifications.
    """

    if not isinstance(title, str):
        return "", ""

    parts = re.split(r"\s[-–—:]\s", title, maxsplit=1)

    disease_candidate = parts[0].strip() if parts else ""

    country_candidate = ""

    if len(parts) > 1:
        country_candidate = parts[1].strip()

    return disease_candidate, country_candidate