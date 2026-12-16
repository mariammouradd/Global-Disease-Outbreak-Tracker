import logging

from src.common import (
    create_directories,
    setup_logging
)

from src.api import main as collect_api_data

from src.scraper import main as scrape_who_reports

from src.profile_data import main as profile_data


def main():

    create_directories()

    logger = setup_logging()

    logger.info("===================================")
    logger.info("GLOBAL DISEASE TRACKER PIPELINE")
    logger.info("===================================")

    try:

        logger.info("STEP 1: Collecting API data.")

        collect_api_data()

        logger.info("STEP 2: Scraping WHO reports.")

        scrape_who_reports()

        logger.info("STEP 3: Profiling collected datasets.")

        profile_data()

        logger.info("Pipeline completed successfully.")

    except Exception:

        logger.exception(
            "Pipeline stopped because an error occurred."
        )

        raise


if __name__ == "__main__":
    main()