import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

sys.path.insert(0, str(Path(__file__).parent))
from lib import Countries, Diseases, Log, clean_ws, load_exceptions, norm_key, read_csv, universal_steps, write_outputs

SRC, OUT = sys.argv[1], Path(sys.argv[2])
DS = STEM = sys.argv[3] if len(sys.argv) > 3 else "who_gho_indicator_catalogue"
C, D, log = Countries(), Diseases(), Log(DS)
exc = load_exceptions(DS)
raw = read_csv(SRC)
PLACEHOLDER = re.compile(r"^(x+|tbd|n/?a|test|-+|\?+)$|^archived, see ", re.I)
CODE_OK = re.compile(r"^[A-Za-z0-9_.\-]+$")
NEAR_DUP_CUTOFF = 96

# ---------------------------------------------------------------- pass 1: field cleaning
recs, rejected = [], []
live_codes = set(raw.IndicatorCode.str.strip()) - {c for c in raw.IndicatorCode if c.endswith("_ARCHIVED")}
seen_codes = set()
for i, r in enumerate(raw.to_dict("records")):
    sr, code = i + 2, clean_ws(r["IndicatorCode"])
    name_o = r["IndicatorName"]
    name = clean_ws(name_o)
    lang = clean_ws(r["Language"]).upper()

    def reject(rule, why, extra=""):
        rejected.append({**r, "source_row": sr, "reject_rule": rule, "reason": why + extra})
        log.add(sr, code, "row", "rejected", rule, name_o, "", note=why + extra)

    if name != name_o:
        kind = "NBSP/zero-width" if re.search("[\u00a0\u200b]", name_o) else "repeated spaces"
        log.add(sr, code, "IndicatorName", "trimmed", "WS-01 whitespace normalised", repr(name_o), name, note=kind)
    if lang != r["Language"]:
        log.add(sr, code, "Language", "standardised", "LANG-01", r["Language"], lang)
    if not code or not CODE_OK.match(code):
        reject("GHO-01", "blank or malformed IndicatorCode"); continue
    if code in seen_codes:
        reject("GHO-01b", "duplicate IndicatorCode (first kept)"); continue
    row_exc = [e for e in exc.get(("IndicatorCode", code), []) if e["field"] == "row"]
    for e in row_exc:
        if e["new_value"] == "reject":
            reject("EXC-02", "manual exception: " + e["reason"]); break
        log.add(sr, code, "row", "manual exception", "EXC-01", "", "kept", "manual", e["confidence"], e["reason"])
    if row_exc and row_exc[0]["new_value"] == "reject":
        continue
    if not name or len(name) < 3 or PLACEHOLDER.search(name):
        reject("GHO-03", "placeholder or stub name, not a real indicator description"); continue
    if code.endswith("_ARCHIVED") and code[: -len("_ARCHIVED")] in live_codes:
        live_name = clean_ws(raw.loc[raw.IndicatorCode == code[: -len("_ARCHIVED")], "IndicatorName"].iloc[0])
        same = "identical name" if live_name == name else f"older/different name; live name: {live_name}"
        reject("GHO-02", "archived copy of a live indicator code; live code kept", f" ({same})"); continue
    seen_codes.add(code)
    recs.append(dict(IndicatorCode=code, IndicatorName=name, IndicatorName_original=name_o, Language=lang,
                     source_row=sr))

df = pd.DataFrame(recs)
flags = {c: [] for c in df.IndicatorCode}

# ---------------------------------------------------------------- pass 2: flags and fuzzy
for r in df.itertuples():
    if r.IndicatorCode.endswith("_ARCHIVED"):
        flags[r.IndicatorCode].append("archived_no_live_twin")
        log.add(r.source_row, r.IndicatorCode, "IndicatorCode", "flagged",
                "GHO-04 archived code with no live twin, kept", note="no live version exists in this file")
    if len(r.IndicatorName.split()) == 1 and len(r.IndicatorName) < 14:
        flags[r.IndicatorCode].append("name_too_generic")
        log.add(r.source_row, r.IndicatorCode, "IndicatorName", "flagged", "NAME-01 single generic word",
                r.IndicatorName)

df["_k"] = df.IndicatorName.map(norm_key)
grp = df.groupby("_k")["IndicatorCode"].apply(list)
df["duplicate_name_of"] = ""
for ks, codes in grp.items():
    if len(codes) > 1:
        for c in codes[1:]:
            df.loc[df.IndicatorCode == c, "duplicate_name_of"] = codes[0]
            flags[c].append("duplicate_name")
            sr = int(df.loc[df.IndicatorCode == c, "source_row"].iloc[0])
            log.add(sr, c, "IndicatorName", "flagged", "DUP-01 same name as another live code, both kept",
                    note=f"same name as {codes[0]}")

# fuzzy near-duplicates (different text, ratio >= cutoff)
keys = df._k.tolist()
M = process.cdist(keys, keys, scorer=fuzz.ratio, score_cutoff=NEAR_DUP_CUTOFF, dtype=np.uint8, workers=2)
df["near_duplicate_of"], df["near_duplicate_score"] = "", ""
for a, b in np.argwhere(np.triu(M > 0, k=1)):
    if keys[a] == keys[b]:
        continue
    ca, cb = df.IndicatorCode.iat[a], df.IndicatorCode.iat[b]
    if df.near_duplicate_of.iat[b] == "":
        df.iat[b, df.columns.get_loc("near_duplicate_of")] = ca
        df.iat[b, df.columns.get_loc("near_duplicate_score")] = str(int(M[a, b]))
        flags[cb].append("near_duplicate_name")
        log.add(int(df.source_row.iat[b]), cb, "IndicatorName", "flagged",
                f"FUZZ-01 near-duplicate name (ratio >= {NEAR_DUP_CUTOFF})", note=f"similar to {ca} ({int(M[a, b])})")

# disease synonym tags + country names inside indicator names
tags_out, ctry_out = [], []
for r in df.itertuples():
    found = []
    for rx, canon, grp_, w, _ in D.rules:
        m = rx.search(r.IndicatorName)
        if m and canon not in [f[0] for f in found]:
            found.append((canon, m.group(0)))
    # drop the generic fallback if a specific influenza subtype is present
    if any(c != "Influenza (subtype not specified)" and "nfluenza" in c for c, _ in found):
        found = [f for f in found if f[0] != "Influenza (subtype not specified)"]
    tags_out.append("; ".join(c for c, _ in found))
    for canon, surface in found:
        if surface.lower() != canon.lower():
            log.add(r.source_row, r.IndicatorCode, "disease_tags", "synonym mapped", "DIS-02 synonym rules",
                    surface, canon, "regex", "high")
    cnt = C.scan_text(r.IndicatorName)
    ctry_out.append("; ".join(C.name(i) for i in cnt))
    for iso in cnt:
        log.add(r.source_row, r.IndicatorCode, "country_mentions", "detected", "CTRY-05 country named in indicator",
                "", C.name(iso), "text scan", note="check for false positive")
df["disease_tags"], df["country_mentions"] = tags_out, ctry_out
df["dq_flags"] = [";".join(flags[c]) for c in df.IndicatorCode]

cols = ["IndicatorCode", "IndicatorName", "IndicatorName_original", "Language", "disease_tags",
        "country_mentions", "duplicate_name_of", "near_duplicate_of", "near_duplicate_score", "dq_flags", "source_row"]
clean = df[cols]
rej = pd.DataFrame(rejected, columns=list(raw.columns) + ["source_row", "reject_rule", "reason"])
clean = universal_steps(clean, log, C, D, [DS], len(rej))
write_outputs(OUT, STEM, clean, rej, log, fmt=sys.argv[4] if len(sys.argv) > 4 else "csv")
lg = log.frame()
print(f"in={len(raw)} clean={len(clean)} rejected={len(rej)} log_rows={len(lg)}  check={len(clean)+len(rej)==len(raw)}")
print(lg.groupby("rule").size().to_string())
print(rej.groupby("reject_rule").size().to_string())
print("disease tags:", clean.disease_tags.str.split("; ").explode().replace("", np.nan).value_counts().to_string())
print("country mentions:", clean[clean.country_mentions != ""][["IndicatorCode", "IndicatorName", "country_mentions"]].to_string())
print(clean[clean.near_duplicate_of != ""][["IndicatorCode", "near_duplicate_of", "near_duplicate_score"]].head(8).to_string())
