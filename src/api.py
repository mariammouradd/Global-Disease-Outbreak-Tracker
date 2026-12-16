import logging
import re

import pandas as pd

from src.common import (
    load_config,
    create_directories,
    create_session,
    make_request,
    save_json,
    save_manifest,
    GHO_RAW_DIR,
    WB_RAW_DIR,
    INTERIM_DIR
)


logger = logging.getLogger("disease_tracker")


def download_gho_catalogue(session, config):
    """
    Download the WHO GHO indicator catalogue.

    This lets us inspect available indicators before choosing
    the exact indicator codes required by the project.
    """

    base_url = config["sources"]["gho"]["base_url"]

    url = f"{base_url}/Indicator"

    logger.info("Downloading WHO GHO indicator catalogue...")

    response = make_request(session, url)

    data = response.json()

    save_json(
        data,
        GHO_RAW_DIR / "who_gho_indicator_catalogue.json"
    )

    save_manifest(
        "gho",
        url,
        "who_gho_indicator_catalogue.json",
        "WHO GHO indicator catalogue",
        "JSON"
    )

    records = data.get("value", [])

    if records:
        dataframe = pd.DataFrame(records)

        output = INTERIM_DIR / "who_gho_indicator_catalogue.csv"

        dataframe.to_csv(output, index=False)

        logger.info(
            "Saved %s WHO indicators.",
            len(dataframe)
        )

    return records


def download_gho_observations(session, config):
    """
    Download observations for explicitly configured GHO indicators.

    Do not add guessed indicator codes. Confirm them first.
    """

    base_url = config["sources"]["gho"]["base_url"]

    indicator_codes = config["sources"]["gho"]["indicator_codes"]

    if not indicator_codes:
        logger.warning(
            "No GHO indicator codes configured. "
            "Only the indicator catalogue will be downloaded."
        )
        return

    for code in indicator_codes:

        if not re.fullmatch(r"[A-Za-z0-9_]+", code):
            logger.warning("Skipping invalid indicator code: %s", code)
            continue

        url = f"{base_url}/{code}"

        logger.info("Downloading GHO indicator: %s", code)

        all_records = []
        next_url = url

        while next_url:

            response = make_request(session, next_url)

            data = response.json()

            all_records.extend(data.get("value", []))

            next_url = data.get("@odata.nextLink")

        save_json(
            all_records,
            GHO_RAW_DIR / f"{code}.json"
        )

        save_manifest(
            "gho",
            url,
            f"{code}.json",
            f"WHO GHO observations for {code}",
            "JSON"
        )

        if all_records:

            dataframe = pd.DataFrame(all_records)

            dataframe.to_csv(
                INTERIM_DIR / f"gho_{code}.csv",
                index=False
            )

            logger.info(
                "Downloaded %s observations for %s.",
                len(dataframe),
                code
            )


def download_world_bank_countries(session, config):
    """
    Download country metadata from the World Bank API.

    Includes country names, ISO codes, region and income level.
    """

    base_url = config["sources"]["world_bank"]["base_url"]

    url = f"{base_url}/country"

    params = {
        "format": "json",
        "per_page": 400
    }

    logger.info("Downloading World Bank country information...")

    response = make_request(
        session,
        url,
        params=params
    )

    result = response.json()

    if len(result) < 2:
        raise ValueError("Unexpected World Bank API response.")

    metadata = result[0]

    records = result[1]

    total_pages = metadata.get("pages", 1)

    for page in range(2, total_pages + 1):

        params["page"] = page

        response = make_request(
            session,
            url,
            params=params
        )

        page_result = response.json()

        records.extend(page_result[1])

    save_json(
        records,
        WB_RAW_DIR / "world_bank_countries.json"
    )

    save_manifest(
        "world_bank",
        url,
        "world_bank_countries.json",
        "World Bank country metadata",
        "JSON"
    )

    rows = []

    for country in records:

        region = country.get("region", {})

        income = country.get("incomeLevel", {})

        lending = country.get("lendingType", {})

        rows.append({
            "country_id": country.get("id"),
            "iso2_code": country.get("iso2Code"),
            "country_name": country.get("name"),
            "region": region.get("value"),
            "income_level": income.get("value"),
            "capital_city": country.get("capitalCity"),
            "latitude": country.get("latitude"),
            "longitude": country.get("longitude"),
            "lending_type": lending.get("value")
        })

    dataframe = pd.DataFrame(rows)

    # Remove aggregate groups that are not individual countries.
    dataframe = dataframe[
        dataframe["region"].notna()
        & (dataframe["region"] != "Aggregates")
    ].copy()

    output = INTERIM_DIR / "world_bank_countries.csv"

    dataframe.to_csv(output, index=False)

    logger.info(
        "Saved %s World Bank country records.",
        len(dataframe)
    )

    return dataframe


def main():

    create_directories()

    config = load_config()

    session = create_session()

    logger.info("Starting API collection.")

    download_gho_catalogue(session, config)

    download_gho_observations(session, config)

    download_world_bank_countries(session, config)

    logger.info("API collection completed.")


if __name__ == "__main__":
    main()