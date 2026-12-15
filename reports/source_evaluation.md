# Source Evaluation

## 1. WHO Disease Outbreak News

Source:
https://www.who.int/emergencies/disease-outbreak-news

Purpose:
To collect published disease outbreak reports.

Useful fields:
- Report title
- Publication date
- Article URL
- Article text

Strengths:
- Official source from the World Health Organization.
- Provides information about reported disease outbreaks.
- Includes publication dates and report descriptions.

Limitations:
- Not every outbreak necessarily receives a published report.
- Report formats and available details may differ.
- Extracted disease and country names may require manual validation.

## 2. WHO Global Health Observatory

Source:
https://ghoapi.azureedge.net/api

Purpose:
To obtain health indicator data for the project.

Strengths:
- Official WHO health data.
- Structured API responses.
- Provides indicator metadata and observations.

Limitations:
- Indicator selection must match the project objective.
- Different indicators may cover different years and countries.
- Some observations may be missing.

## 3. World Bank

Source:
https://api.worldbank.org/v2

Purpose:
To obtain country-level metadata.

Useful fields:
- Country name
- ISO country code
- Region
- Income group
- Capital city

Strengths:
- Structured API.
- Provides standardized country information.
- Useful for enriching WHO report records.

Limitations:
- Country classifications can change over time.
- Some territories and aggregate groups need special handling.
- Country names may differ between sources.

## 4. Overall Evaluation

The three sources provide complementary information.

WHO Disease Outbreak News supplies report-level information.
WHO GHO provides health indicator information.
The World Bank supplies country-level metadata.

Country matching should use ISO codes where possible.
Text-based country matching should be validated before integration.