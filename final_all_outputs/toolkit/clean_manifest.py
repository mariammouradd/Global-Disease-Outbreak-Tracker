import re, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from lib import Countries, Diseases, Log, clean_ws, load_exceptions, universal_steps, write_outputs
SRC, OUT = sys.argv[1], Path(sys.argv[2]); DS = STEM = sys.argv[3] if len(sys.argv) > 3 else "manifest"
log = Log(DS)
C, D, exc = Countries(), Diseases(), load_exceptions(DS)
lines = Path(SRC).read_text(encoding="utf-8-sig").splitlines()
hdr = lines[0]
# R-HDR: header and first record were fused (no newline). Split at the first ISO timestamp.
m = re.search(r"(\d{4}-\d{2}-\d{2}T[\d:.]+\+00:00,.*)$", hdr)
rows_txt = [l for l in lines[1:] if l.strip()]
if m:
    first_rec, hdr_fixed = m.group(1), hdr[:m.start()]
    log.add(1, "header", "header", "repaired", "HDR-01 header fused with first record",
            hdr[:60] + "...", hdr_fixed, note="first record recovered as data row 1")
    for e in exc.get(("header", "fused"), []):
        log.add(1, "header", "header", "manual exception", "EXC-01", hdr[:60] + "...", hdr_fixed, "manual", e["confidence"], e["reason"])
    rows_txt = [first_rec] + rows_txt
else:
    hdr_fixed = hdr
cols = hdr_fixed.split(",")
recs, rej = [], []
for i, l in enumerate(rows_txt):
    sr = i + 2
    p = [clean_ws(x) for x in l.split(",")]
    if len(p) != len(cols):
        rej.append(dict(zip(cols, p + [""] * (len(cols) - len(p))), source_row=sr, reject_rule="MAN-01", reason="wrong column count")); continue
    r = dict(zip(cols, p))
    ts = pd.to_datetime(r["retrieved_at_utc"], utc=True, errors="coerce")
    if pd.isna(ts):
        rej.append({**r, "source_row": sr, "reject_rule": "MAN-02", "reason": "unparseable timestamp"}); continue
    new = ts.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    log.add(sr, r["filename"], "retrieved_at_utc", "standardised", "DATE-01 ISO-8601 UTC with Z", r["retrieved_at_utc"], new)
    r["retrieved_at_utc"] = new
    for col, f, rule in (("source", str.upper, "TXT-01 source uppercased"), ("format", str.upper, "TXT-02 format uppercased")):
        if r[col] != f(r[col]):
            log.add(sr, r["filename"], col, "standardised", rule, r[col], f(r[col])); r[col] = f(r[col])
    r["source_row"] = sr
    recs.append(r)
df = pd.DataFrame(recs)
df["repeat_retrieval"] = df.duplicated(["url", "filename"], keep=False)
for r in df[df.repeat_retrieval].itertuples():
    log.add(r.source_row, r.filename, "row", "flagged", "DUP-01 same url+filename retrieved more than once, both kept",
            note="different timestamps; later retrieval is the current one")
df["dq_flags"] = df.repeat_retrieval.map({True: "repeat_retrieval", False: ""})
df = df.drop(columns="repeat_retrieval")
conf = df.groupby("filename").url.transform("nunique") > 1
for r in df[conf].itertuples():
    log.add(r.source_row, r.filename, "url", "flagged", "MAN-03 same filename maps to more than one url")
df.loc[conf, "dq_flags"] = (df.loc[conf, "dq_flags"] + ";filename_url_conflict").str.strip(";")
df["is_latest_retrieval"] = df.groupby(["url", "filename"]).retrieved_at_utc.transform("max") == df.retrieved_at_utc
df = universal_steps(df, log, C, D, [DS], len(rej))
write_outputs(OUT, STEM, df, pd.DataFrame(rej, columns=cols + ["source_row", "reject_rule", "reason"]), log)
print(df.to_string()); print("in", len(rows_txt), "clean", len(df), "rejected", len(rej), "log", len(log.rows))
