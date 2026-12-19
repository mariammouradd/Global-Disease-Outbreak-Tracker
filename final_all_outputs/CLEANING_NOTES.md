# Final package: all five steps applied to every file

Format rule: CSV input -> CSV output, JSON input -> JSON output (clean, rejected and log files).

Every dataset's cleaning log ends with five STEP-RUN lines (one per requirement) that state exactly what that step did on that file, including when it found nothing:
1. Standardize country names (all text fields scanned; canonical name + ISO3 in scan_countries / scan_country_iso3)
2. Fuzzy matching (short text cells tested; accepted only at score >= 88 with a 6 point gap; hits are listed, never silently applied)
3. Disease synonyms (all text fields scanned; canonical names in scan_diseases)
4. Manual exceptions (entries in toolkit/config/manual_exceptions.csv; count available vs applied)
5. Rejected rows and decisions (rejected file + one log line per decision)

Datasets: world_bank_countries (csv), world_bank_countries_json, who_don_records (csv), who_don_listing (json), who_gho_indicator_catalogue (csv), _json, _json_2, _json_3, manifest, manifest_2, manifest_3.
Where a step finds nothing in a file (e.g. no disease names in World Bank data), its STEP-RUN line says 0.
