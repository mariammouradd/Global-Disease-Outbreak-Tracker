import logging

import pandas as pd

from src.common import (
    create_directories,
    INTERIM_DIR,
    REPORTS_DIR
)


logger = logging.getLogger("disease_tracker")


FILES_TO_PROFILE = [
    "who_don_records.csv",
    "world_bank_countries.csv",
    "who_gho_indicator_catalogue.csv"
]


def profile_dataframe(dataframe, filename):
    """Generate a basic data-quality profile."""

    lines = []

    lines.append(f"## {filename}")
    lines.append("")

    lines.append(
        f"- Number of rows: {len(dataframe)}"
    )

    lines.append(
        f"- Number of columns: {len(dataframe.columns)}"
    )

    lines.append("")

    lines.append("### Column information")

    lines.append("")

    for column in dataframe.columns:

        missing = int(dataframe[column].isna().sum())

        unique = int(dataframe[column].nunique(dropna=True))

        lines.append(
            f"- **{column}**: "
            f"type={dataframe[column].dtype}, "
            f"missing={missing}, "
            f"unique={unique}"
        )

    lines.append("")

    lines.append("### Missing values")

    lines.append("")

    missing_values = dataframe.isna().sum()

    for column, count in missing_values.items():

        percentage = (
            count / len(dataframe) * 100
            if len(dataframe) > 0
            else 0
        )

        lines.append(
            f"- {column}: {count} "
            f"({percentage:.2f}%)"
        )

    lines.append("")

    lines.append("### Duplicate rows")

    lines.append("")

    lines.append(
        f"- Duplicate rows: {dataframe.duplicated().sum()}"
    )

    lines.append("")

    return lines


def main():

    create_directories()

    report_lines = [
        "# Initial Data Quality Report",
        "",
        "This report profiles the collected source datasets "
        "before the main cleaning stage.",
        ""
    ]

    for filename in FILES_TO_PROFILE:

        filepath = INTERIM_DIR / filename

        if not filepath.exists():

            logger.warning(
                "Dataset not found: %s",
                filepath
            )

            continue

        dataframe = pd.read_csv(filepath)

        report_lines.extend(
            profile_dataframe(
                dataframe,
                filename
            )
        )

    output = REPORTS_DIR / "data_quality_report.md"

    output.write_text(
        "\n".join(report_lines),
        encoding="utf-8"
    )

    logger.info(
        "Data quality report saved to %s.",
        output
    )


if __name__ == "__main__":
    main()