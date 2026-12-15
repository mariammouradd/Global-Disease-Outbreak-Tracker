
import logging
import time
from urllib.parse import urlparse

import pandas as pd
from bs4 import BeautifulSoup

from src.common import (
    load_config,
    create_directories,
    create_session,
    make_request,
    save_json,
    save_manifest,
    WHO_RAW_DIR,
    INTERIM_DIR,
)

from src.text_processing import (
    extract_title,
    extract_publication_date,
    extract_article_text,
    extract_candidates,
)


logger = logging.getLogger("disease_tracker")

DON_API_URL = "https://www.who.int/api/news/diseaseoutbreaknews"

WHO_REPORT_BASE_URL = (
    "https://www.who.int/emergencies/"
    "disease-outbreak-news/item/"
)

OUTPUT_COLUMNS = [
    "source",
    "url",
    "title",
    "publication_date_raw",
    "article_text",
    "disease_candidate",
    "country_candidate",
]


def build_report_url(item):
    """
    Build the correct WHO Disease Outbreak News report URL.

    WHO API records may contain a relative URL, an absolute URL,
    or just a report slug.
    """

    possible_fields = [
        "ItemDefaultUrl",
        "DefaultUrl",
        "Url",
        "url",
        "ItemUrl",
        "UrlName",
    ]

    raw_url = None

    for field in possible_fields:
        value = item.get(field)

        if value:
            raw_url = str(value).strip()
            break

    if not raw_url:
        return None

    # Extract the final path component, whether the value is
    # a relative path, an absolute URL, or just a slug.
    parsed_url = urlparse(raw_url)

    path = parsed_url.path if parsed_url.path else raw_url

    slug = path.rstrip("/").split("/")[-1].strip()

    if not slug:
        return None

    # Avoid adding the WHO route twice.
    if slug.lower() in ("item", "record"):
        return None

    return WHO_REPORT_BASE_URL + slug


def get_report_title(item):
    """Extract the report title from the WHO API record."""

    for field in ["Title", "title", "ItemTitle"]:
        value = item.get(field)

        if value:
            return str(value).strip()

    return ""


def get_report_date(item):
    """Extract the publication date from the WHO API record."""

    for field in [
        "PublicationDate",
        "Date",
        "date",
        "PublishedDate",
        "FirstPublicationDate",
    ]:
        value = item.get(field)

        if value:
            return str(value)

    return ""


def extract_api_records(data):
    """Extract report records from the WHO API response."""

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ["value", "Value", "results", "items"]:
            records = data.get(key)

            if isinstance(records, list):
                return records

    logger.warning(
        "Unexpected WHO API response format: %s",
        type(data).__name__,
    )

    return []


def get_report_list(session, max_reports):
    """
    Retrieve WHO Disease Outbreak News listing metadata
    and save the original API response.
    """

    logger.info("Requesting WHO Disease Outbreak News listing.")

    response = make_request(session, DON_API_URL)

    data = response.json()

    save_json(
        data,
        WHO_RAW_DIR / "who_don_listing.json",
    )

    save_manifest(
        "who",
        DON_API_URL,
        "who_don_listing.json",
        "WHO Disease Outbreak News listing",
        "JSON",
    )

    records = extract_api_records(data)

    logger.info(
        "WHO API returned %s report records.",
        len(records),
    )

    return records[:max_reports]


def scrape_report(session, item, index):
    """
    Download and process one WHO outbreak report.

    Returns None if no valid report URL is available.
    """

    url = build_report_url(item)

    if not url:
        logger.warning(
            "Skipping report %s because it has no valid URL.",
            index,
        )
        return None

    logger.info("Downloading report %s: %s", index, url)

    response = make_request(session, url)

    html = response.text

    if not html:
        logger.warning(
            "Report %s returned an empty HTML response.",
            index,
        )
        return None

    # Save original HTML for reproducibility.
    filename = f"who_report_{index:04d}.html"

    html_path = WHO_RAW_DIR / filename

    html_path.write_text(
        html,
        encoding="utf-8",
    )

    save_manifest(
        "who",
        url,
        filename,
        "Original WHO report HTML",
        "HTML",
    )

    soup = BeautifulSoup(html, "lxml")

    # Extract report information.
    title = extract_title(soup)

    if not title:
        title = get_report_title(item)

    publication_date = extract_publication_date(soup)

    if not publication_date:
        publication_date = get_report_date(item)

    article_text = extract_article_text(soup)

    # Extract candidate disease and country names.
    disease, country = extract_candidates(title)

    return {
        "source": "WHO Disease Outbreak News",
        "url": url,
        "title": title,
        "publication_date_raw": publication_date,
        "article_text": article_text,
        "disease_candidate": disease,
        "country_candidate": country,
    }


def save_results(processed_records):
    """Save successfully processed reports to a CSV file."""

    dataframe = pd.DataFrame(
        processed_records,
        columns=OUTPUT_COLUMNS,
    )

    output = INTERIM_DIR / "who_don_records.csv"

    dataframe.to_csv(
        output,
        index=False,
        encoding="utf-8-sig",
    )

    logger.info(
        "Saved %s WHO reports to %s.",
        len(dataframe),
        output,
    )

    return dataframe


def main():
    """Run the complete WHO Disease Outbreak News scraper."""

    create_directories()

    config = load_config()

    session = create_session()

    who_config = config["sources"]["who_don"]

    max_reports = int(who_config["max_reports"])

    delay = float(
        who_config["request_delay_seconds"]
    )

    logger.info("Starting WHO report scraping.")

    processed_records = []

    failed_reports = 0

    try:
        records = get_report_list(
            session,
            max_reports,
        )

        if not records:
            logger.warning(
                "No WHO report records were found."
            )

            return save_results(processed_records)

        logger.info(
            "Starting to process %s reports.",
            len(records),
        )

        for index, item in enumerate(records, start=1):

            try:
                result = scrape_report(
                    session,
                    item,
                    index,
                )

                if result:
                    processed_records.append(result)

                    logger.info(
                        "Successfully processed report %s of %s.",
                        index,
                        len(records),
                    )
                else:
                    failed_reports += 1

            except Exception as error:
                failed_reports += 1

                logger.error(
                    "Failed to process report %s: %s",
                    index,
                    error,
                )

            # Avoid sending requests too quickly.
            if index < len(records):
                time.sleep(delay)

    except Exception:
        logger.exception(
            "The WHO listing could not be downloaded."
        )
        raise

    finally:
        if hasattr(session, "close"):
            session.close()

    dataframe = save_results(processed_records)

    logger.info("----------------------------------")
    logger.info("WHO SCRAPING SUMMARY")
    logger.info("Total reports found: %s", len(records))
    logger.info("Successfully processed: %s", len(dataframe))
    logger.info("Failed or skipped: %s", failed_reports)
    logger.info("----------------------------------")

    return dataframe


if __name__ == "__main__":
    main()
