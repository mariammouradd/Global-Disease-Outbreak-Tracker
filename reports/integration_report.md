# Integration Report

## Purpose

This report describes the planned integration of the collected
datasets.

## Data Sources

1. WHO Disease Outbreak News
2. WHO Global Health Observatory
3. World Bank country metadata

## Integration Approach

WHO outbreak reports contain report-level information.

World Bank country metadata can enrich report records using
standardized country identifiers.

Country names should first be standardized and matched to
World Bank ISO codes.

WHO GHO observations should be integrated using the indicator
and country identifiers required by the project.

## Matching Issues

Possible issues include:

- Different country name spellings.
- Missing country information.
- Territories and aggregate regions.
- Different date coverage.
- Missing indicator observations.

## Final Integration

The final integrated dataset will be produced after cleaning,
date transformation, and matching validation.