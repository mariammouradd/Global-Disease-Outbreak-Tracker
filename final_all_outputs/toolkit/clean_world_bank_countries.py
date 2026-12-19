import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from lib import Countries, Diseases, Log, clean_ws, load_exceptions, read_csv, universal_steps, write_outputs

SRC = sys.argv[1]
OUT = Path(sys.argv[2])
STEM = sys.argv[3] if len(sys.argv) > 3 else "world_bank_countries"
DS = STEM
IS_JSON = SRC.lower().endswith(".json")
FMT = "json" if IS_JSON else "csv"

C, D, log, exc = Countries(), Diseases(), Log(DS), load_exceptions("world_bank_countries")
if IS_JSON:
    import json
    recs_in = json.load(open(SRC, encoding="utf-8"))
    raw = pd.DataFrame([{
        "country_id": x["id"], "iso2_code": x["iso2Code"], "country_name": x["name"],
        "region": x["region"]["value"], "income_level": x["incomeLevel"]["value"],
        "capital_city": x["capitalCity"], "latitude": x["latitude"], "longitude": x["longitude"],
        "lending_type": x["lendingType"]["value"], "region_id": x["region"]["id"],
        "admin_region": x["adminregion"]["value"], "admin_region_id": x["adminregion"]["id"],
        "income_level_id": x["incomeLevel"]["id"], "lending_type_id": x["lendingType"]["id"]} for x in recs_in]
    ).astype(str)
else:
    raw = read_csv(SRC)
EXTRA = [c for c in raw.columns if c not in ("country_id", "iso2_code", "country_name", "region", "income_level",
                                              "capital_city", "latitude", "longitude", "lending_type")]
rows, rejected = [], []
INCOME = {"Low income", "Lower middle income", "Upper middle income", "High income"}
LENDING = {"IDA", "IBRD", "Blend", "Not classified"}
seen_ids = set()

for i, r in enumerate(raw.to_dict("records")):
    sr, row = i + 2, {}
    key = r["country_id"]
    flags = []
    # R-WS: whitespace/NBSP normalisation on every cell
    for col, v in r.items():
        nv = clean_ws(v)
        if nv != v:
            log.add(sr, key, col, "trimmed", "WS-01 whitespace normalised", repr(v), nv)
        row[col] = nv

    # R-AGG: regional / income-group aggregates are not countries
    if row["region"].strip().lower() == "aggregates":
        rejected.append({**r, "source_row": sr, "reject_rule": "WB-AGG",
                         "reason": "aggregate (region/income/lending group), not a country"})
        log.add(sr, key, "row", "rejected", "WB-AGG", row["country_name"], "", note="region is 'Aggregates'")
        continue
    # R-ID: country_id must be a unique known ISO3 / World Bank code
    cid = row["country_id"].upper()
    if cid != row["country_id"]:
        log.add(sr, key, "country_id", "uppercased", "ID-01", row["country_id"], cid)
        row["country_id"] = cid
    if cid in seen_ids or cid not in C.canon:
        rejected.append({**r, "source_row": sr, "reject_rule": "ID-02",
                         "reason": "duplicate or unknown country_id"})
        log.add(sr, key, "row", "rejected", "ID-02", note="duplicate or unknown country_id")
        continue
    seen_ids.add(cid)

    # R-NAME: standardise the name and cross-check with the code via exact+fuzzy matching
    orig = row["country_name"]
    res = C.resolve(orig)
    std = C.name(cid)
    if res["iso3"] and res["iso3"] != cid:
        flags.append("name_code_conflict")
        log.add(sr, key, "country_name", "conflict", "NAME-02 name resolves to a different ISO3",
                orig, f"{res['iso3']} vs {cid}", res["method"], note="country_id kept")
    elif not res["iso3"]:
        flags.append("name_unresolved")
        log.add(sr, key, "country_name", "unresolved", "NAME-03", orig, "", res["method"], note=res["note"])
    row["country_name_original"] = orig
    row["country_name"] = std
    if std != orig:
        log.add(sr, key, "country_name", "standardised", "NAME-01 canonical name from ISO3",
                orig, std, res["method"], "high" if res["method"] in ("exact", "code") else "medium",
                res["note"])

    # R-ISO2
    c = C.codes
    import pycountry
    pc = pycountry.countries.get(alpha_3=cid)
    if pc and pc.alpha_2 != row["iso2_code"]:
        flags.append("iso2_mismatch")
        log.add(sr, key, "iso2_code", "conflict", "ISO2-01", row["iso2_code"], pc.alpha_2, note="kept source value")
    if cid in ("CHI", "XKX"):
        log.add(sr, key, "country_id", "kept", "ID-03 World Bank code that is not in ISO 3166",
                cid, cid, note="Channel Islands / Kosovo are World Bank groupings or codes")

    # R-DOMAIN
    for col, allowed in (("income_level", INCOME), ("lending_type", LENDING)):
        if row[col] not in allowed:
            flags.append(f"{col}_invalid")
            log.add(sr, key, col, "flagged", "DOM-01 value outside the known list", row[col])

    # R-COORD
    for col, lim in (("latitude", 90), ("longitude", 180)):
        v = row[col]
        if v == "":
            flags.append(f"missing_{col}")
            log.add(sr, key, col, "left blank", "NULL-01 missing value, not imputed")
        else:
            try:
                if abs(float(v)) > lim:
                    raise ValueError
            except ValueError:
                flags.append(f"{col}_invalid")
                log.add(sr, key, col, "flagged", "COORD-01 not numeric or out of range", v)

    # R-CAPITAL
    if row["capital_city"] == "":
        flags.append("missing_capital_city")
        log.add(sr, key, "capital_city", "left blank", "NULL-01 missing value, not imputed")

    # R-EXC: manual exceptions
    for e in exc.get(("country_id", cid), []):
        old = row[e["field"]]
        row[e["field"]] = e["new_value"]
        log.add(sr, key, e["field"], "manual exception", "EXC-01", old, e["new_value"], "manual",
                e["confidence"], f'{e["reason"]} | {e["evidence"]}')

    row["dq_flags"] = ";".join(flags)
    row["source_row"] = sr
    rows.append(row)

cols = ["country_id", "iso2_code", "country_name", "country_name_original", "region", "income_level",
        "capital_city", "latitude", "longitude", "lending_type"] + EXTRA + ["dq_flags", "source_row"]
clean = pd.DataFrame(rows)[cols]
rej_cols = list(raw.columns) + ["source_row", "reject_rule", "reason"]
rej = pd.DataFrame(rejected, columns=rej_cols)
clean = universal_steps(clean, log, C, D, ["world_bank_countries"], len(rej))
write_outputs(OUT, STEM, clean, rej, log, fmt=FMT)

lg = log.frame()
print(f"in={len(raw)} clean={len(clean)} rejected={len(rej)} log_rows={len(lg)}")
print(lg.groupby(["rule"]).size().sort_values(ascending=False).to_string())
print("regions:", sorted(clean.region.unique()))
print(clean[clean.dq_flags != ""][["country_id", "country_name", "dq_flags"]].to_string())
