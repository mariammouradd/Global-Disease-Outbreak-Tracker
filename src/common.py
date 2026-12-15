from pathlib import Path
import json
import logging
import time

import requests
import yaml


# Project root directory
ROOT_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
REJECTED_DIR = DATA_DIR / "rejected"
FINAL_DIR = DATA_DIR / "final"

WHO_RAW_DIR = RAW_DIR / "who"
GHO_RAW_DIR = RAW_DIR / "gho"
WB_RAW_DIR = RAW_DIR / "world_bank"

LOG_DIR = ROOT_DIR / "logs"
REPORTS_DIR = ROOT_DIR / "reports"


def create_directories():
    """Create all required project directories."""

    directories = [
        WHO_RAW_DIR,
        GHO_RAW_DIR,
        WB_RAW_DIR,
        INTERIM_DIR,
        REJECTED_DIR,
        FINAL_DIR,
        LOG_DIR,
        REPORTS_DIR,
        REPORTS_DIR / "figures",
    ]

    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)


def load_config():
    """Load project configuration from config.yaml."""

    config_path = ROOT_DIR / "config.yaml"

    with open(config_path, "r", encoding="utf-8") as file:
        return yaml.safe_load(file)


def setup_logging():
    """Configure logging for the project."""

    create_directories()

    log_file = LOG_DIR / "pipeline.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler()
        ],
        force=True
    )

    return logging.getLogger("disease_tracker")


def create_session():
    """Create an HTTP session with a project user agent."""

    config = load_config()

    session = requests.Session()

    session.headers.update({
        "User-Agent": config["collection"]["user_agent"],
        "Accept": "application/json, text/html"
    })

    return session


def save_json(data, filepath):
    """Save collected data as JSON."""

    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    with open(filepath, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)

    logging.info("Saved JSON: %s", filepath)


def save_manifest(source, url, filename, description, file_format):
    """Record where a raw dataset came from."""

    manifest_path = RAW_DIR / source / "MANIFEST.csv"

    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    file_exists = manifest_path.exists()

    import csv
    from datetime import datetime, timezone

    with open(
        manifest_path,
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.writer(file)

        if not file_exists:
            writer.writerow([
                "retrieved_at_utc",
                "source",
                "url",
                "filename",
                "description",
                "format"
            ])

        writer.writerow([
            datetime.now(timezone.utc).isoformat(),
            source,
            url,
            filename,
            description,
            file_format
        ])


def make_request(session, url, params=None, timeout=30):
    """Send a GET request with basic retry handling."""

    logger = logging.getLogger("disease_tracker")

    for attempt in range(3):

        try:
            response = session.get(
                url,
                params=params,
                timeout=timeout
            )

            response.raise_for_status()

            return response

        except requests.RequestException as error:

            logger.warning(
                "Request failed (%s/3): %s",
                attempt + 1,
                error
            )

            if attempt == 2:
                raise

            time.sleep(2 ** attempt)