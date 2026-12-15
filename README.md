# Global-Disease-Outbreak-Tracker


## Project Overview

This project aims to build a structured dataset of
reported global disease outbreaks using publicly
available information from the World Health
Organization and the World Bank.

The project combines WHO Disease Outbreak News, WHO Global Health
Observatory data, and World Bank country information.

The objective is to prepare structured data that can support
analysis of outbreak reporting patterns across countries and time.

Important: WHO outbreak news reports are publications, not
confirmed counts of infections or cases.

## Main Objectives

- Collect disease outbreak reports.
- Extract disease names, countries and dates.
- Standardize country names and disease categories.
- Organize outbreak reports by country and ISO week.
- Enrich the dataset with country information.
- Validate and visualize the final dataset.

## Data Sources

### WHO Disease Outbreak News

Used to collect outbreak report titles, publication dates,
report URLs, and available article text.

Website:
https://www.who.int/emergencies/disease-outbreak-news

### WHO Global Health Observatory

Used to retrieve health indicators.

API:
https://ghoapi.azureedge.net/api

The required indicator codes must be confirmed before downloading
specific indicator observations.

### World Bank

Used to retrieve country metadata, including country names,
ISO codes, regions, and income groups.

API:
https://api.worldbank.org/v2

## Tools

- Python
- Pandas
- Requests
- BeautifulSoup
- lxml
- PyYAML
- Matplotlib
- Git and GitHub

## Project Structure

- data/raw: Original downloaded source data.
- data/interim: Intermediate structured datasets.
- data/rejected: Records rejected during later cleaning.
- data/final: Final integrated datasets.
- src: Python source code.
- reports: Data quality and project reports.
- logs: Execution logs.
- notebooks: Exploratory analysis.
  
## Installation

Create and activate a virtual environment:

Windows PowerShell:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

Install dependencies:

    python -m pip install -r requirements.txt

## Running the Project

Run API collection:

    python -m src.api

Run WHO scraping:

    python -m src.scraper

Generate the data quality report:

    python -m src.profile_data

Run the complete collection pipeline:

    python -m src.pipeline

## Reproducibility

Original API responses and WHO report HTML snapshots are stored
in data/raw.

Intermediate CSV datasets are stored in data/interim.

Each raw source folder contains a MANIFEST.csv documenting
retrieval dates, source URLs, filenames, descriptions, and formats.

## Limitations

- WHO reports describe published outbreak news, not all outbreaks.
- A report count must not be interpreted as an infection count.
- Disease and country candidates extracted from titles require
  validation.
- Publication dates may be missing or formatted differently.
- Some WHO website structures may change over time.
- GHO indicators must be selected according to the project
  requirements.
  
## Team Members

- habiba moustafa taha
- mariam mourad kamel
- aly moustafa omar
- amr atef kamal
- mohamed mahmoud mourad

## Project Status

Initial setup and repository preparation.
