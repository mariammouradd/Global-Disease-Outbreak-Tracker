# Initial Data Quality Report

This report profiles the collected source datasets before the main cleaning stage.

## who_don_records.csv

- Number of rows: 50
- Number of columns: 7

### Column information

- **source**: type=str, missing=0, unique=1
- **url**: type=str, missing=0, unique=50
- **title**: type=str, missing=0, unique=47
- **publication_date_raw**: type=str, missing=0, unique=50
- **article_text**: type=str, missing=0, unique=50
- **disease_candidate**: type=str, missing=0, unique=28
- **country_candidate**: type=str, missing=0, unique=26

### Missing values

- source: 0 (0.00%)
- url: 0 (0.00%)
- title: 0 (0.00%)
- publication_date_raw: 0 (0.00%)
- article_text: 0 (0.00%)
- disease_candidate: 0 (0.00%)
- country_candidate: 0 (0.00%)

### Duplicate rows

- Duplicate rows: 0

## world_bank_countries.csv

- Number of rows: 217
- Number of columns: 9

### Column information

- **country_id**: type=str, missing=0, unique=217
- **iso2_code**: type=str, missing=1, unique=216
- **country_name**: type=str, missing=0, unique=217
- **region**: type=str, missing=0, unique=7
- **income_level**: type=str, missing=0, unique=4
- **capital_city**: type=str, missing=6, unique=211
- **latitude**: type=float64, missing=6, unique=211
- **longitude**: type=float64, missing=6, unique=211
- **lending_type**: type=str, missing=0, unique=4

### Missing values

- country_id: 0 (0.00%)
- iso2_code: 1 (0.46%)
- country_name: 0 (0.00%)
- region: 0 (0.00%)
- income_level: 0 (0.00%)
- capital_city: 6 (2.76%)
- latitude: 6 (2.76%)
- longitude: 6 (2.76%)
- lending_type: 0 (0.00%)

### Duplicate rows

- Duplicate rows: 0

## who_gho_indicator_catalogue.csv

- Number of rows: 3099
- Number of columns: 3

### Column information

- **IndicatorCode**: type=str, missing=0, unique=3099
- **IndicatorName**: type=str, missing=0, unique=2863
- **Language**: type=str, missing=0, unique=1

### Missing values

- IndicatorCode: 0 (0.00%)
- IndicatorName: 0 (0.00%)
- Language: 0 (0.00%)

### Duplicate rows

- Duplicate rows: 0
