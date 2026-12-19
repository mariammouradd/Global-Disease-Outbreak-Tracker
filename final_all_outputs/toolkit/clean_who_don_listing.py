import html, json, re, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from lib import Countries, Diseases, Log, clean_ws, load_exceptions, universal_steps, write_outputs

SRC, OUT = sys.argv[1], Path(sys.argv[2])
DS = STEM = sys.argv[3] if len(sys.argv) > 3 else "who_don_listing"
BASE_URL = "https://www.who.int/emergencies/disease-outbreak-news/item/"
C, D, log, exc = Countries(), Diseases(), Log(DS), load_exceptions("who_don_records", "who_don_listing")
doc = json.load(open(SRC, encoding="utf-8"))
items = doc["value"]
HTML_FIELDS = ["Overview", "Epidemiology", "Response", "Advice", "Assessment", "FurtherInformation", "Summary"]

def strip_html(s):
    if not s:
        return ""
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    return html.unescape(s)

def title_country(title):
    """tail after a dash -> 'in X' phrase -> any country named in the title."""
    for part in reversed(re.split(r"\s[-–—]\s", title)):
        m = re.search(r"\b(?:in|from)\s+(?:the\s+)?(.+)$", part)
        for cand in ([m.group(1)] if m else []) + [part]:
            r = C.resolve(cand)
            if r["iso3"]:
                return r
    cnt = C.scan_text(title)
    if cnt:
        iso = cnt.most_common(1)[0][0]
        return dict(iso3=iso, method="text_scan", score=100, note="", n=len(cnt))
    return dict(iso3="", method="unresolved", score=0, note="")

recs, rejected, seen_id, seen_url = [], [], set(), set()
for i, it in enumerate(items):
    sr = i + 1
    key = it.get("UrlName") or it.get("Id") or str(sr)
    def reject(rule, why):
        rejected.append({**it, "source_row": sr, "reject_rule": rule, "reason": why})
        log.add(sr, key, "row", "rejected", rule, note=why)
    if not it.get("UrlName") or not it.get("Title", "").strip():
        reject("LST-01", "blank UrlName or Title"); continue
    if it.get("Id") in seen_id or it["UrlName"] in seen_url:
        reject("LST-02", "duplicate Id or UrlName (first kept)"); continue
    pub = pd.to_datetime(it.get("PublicationDate"), utc=True, errors="coerce")
    if pd.isna(pub):
        reject("LST-03", "unparseable PublicationDate"); continue
    seen_id.add(it.get("Id")); seen_url.add(it["UrlName"])
    r = {}
    flags = []
    for k, v in it.items():            # whitespace on every plain string field
        if k in HTML_FIELDS or not isinstance(v, str):
            r[k] = v; continue
        nv = clean_ws(v)
        if nv != v:
            log.add(sr, key, k, "trimmed", "WS-01 whitespace normalised", repr(v)[:80], nv[:80])
        r[k] = nv
    for k in HTML_FIELDS:              # HTML -> plain text
        v = it.get(k)
        if isinstance(v, str) and v:
            t = strip_html(v)
            t = "\n".join(clean_ws(x) for x in t.split("\n") if clean_ws(x))
            r[k] = t
            if t != v:
                log.add(sr, key, k, "html stripped", "HTML-01 tags removed, entities decoded, whitespace normalised",
                        v[:40], t[:40])
        else:
            r[k] = None
    title = re.sub(r"\s*[–—]\s*", " - ", clean_ws(it["Title"]))
    if title != it["Title"]:
        log.add(sr, key, "Title", "standardised", "TITLE-01 dash/whitespace to ' - '", it["Title"], title)
    r["Title"] = title
    # dates (ISO-8601 UTC)
    for dk in ("PublicationDate", "PublicationDateAndTime", "LastModified", "DateCreated"):
        t = pd.to_datetime(it.get(dk), utc=True, errors="coerce")
        r[dk] = t.strftime("%Y-%m-%dT%H:%M:%SZ") if pd.notna(t) else None
    r["publication_year"] = int(pub.year)
    r["url"] = BASE_URL + it["UrlName"]
    # disease: title first, then article text
    d, g = D.best(title)
    dsrc = "title"
    GENERIC = "Influenza (subtype not specified)"
    if not d or d == GENERIC:
        t, tg = D.best(r.get("Overview") or "")
        if t and t != GENERIC:
            d, g, dsrc = t, tg, "overview_text"
        elif not d:
            d, g, dsrc = t, tg, "overview_text"
    if not d:
        dsrc = ""
        flags.append("disease_unresolved")
    # country
    res = title_country(title)
    iso, cmethod = res["iso3"], res["method"]
    if res.get("n", 1) > 1:
        flags.append("multi_country_title")
    for e in exc.get(("url", r["url"]), []):
        if e["field"] == "country" and not iso:
            iso, cmethod = C.resolve(e["new_value"])["iso3"], "manual"
            log.add(sr, key, "country", "manual exception", "EXC-01", C.name(res["iso3"]), C.name(iso), "manual",
                    e["confidence"], e["reason"])
        if e["field"] == "disease" and not d:
            log.add(sr, key, "disease", "manual exception", "EXC-01", d, e["new_value"], "manual", e["confidence"], e["reason"])
            d, g, dsrc = e["new_value"], D.group.get(e["new_value"], ""), "manual"
            flags.append("disease_manual_low_confidence")
    if not iso:   # fallback: exactly one country named in the article text
        cnt = C.scan_text(r.get("Overview") or "")
        if len(cnt) == 1:
            iso, cmethod = next(iter(cnt)), "overview_text"
            log.add(sr, key, "country", "derived", "CTRY-07 only country named in article text", title, C.name(iso),
                    cmethod, "medium")
            flags.append("country_from_text")
    if cmethod == "fuzzy_auto":
        log.add(sr, key, "country", "fuzzy matched", "CTRY-02 fuzzy match", title, C.name(iso), "fuzzy_auto", "medium", res["note"])
    if not iso:
        flags.append("country_unresolved")
    elif cmethod != "overview_text":
        log.add(sr, key, "country", "derived", "CTRY-06 country from title", title, C.name(iso), cmethod, "high")
    if d:
        log.add(sr, key, "disease", "derived", "DIS-02 synonym rules", title, d, dsrc, "high" if dsrc == "title" else "medium")
    r.update(disease_standardized=d or None, disease_group=g or None, disease_source=dsrc or None,
             country_standardized=C.name(iso) or None, iso3=iso or None, country_source=cmethod,
             dq_flags=";".join(flags), source_row=sr)
    recs.append(r)

clean = pd.DataFrame(recs)
clean = clean.drop(columns=[c for c in clean.columns if clean[c].isna().all()])   # fields empty in every record
dropped = sorted(set(items[0]) - set(clean.columns)) if len(clean) else []
if dropped:
    log.add(0, "-", "columns", "dropped", "COL-01 field is empty/null in every record", ",".join(dropped))
rej = pd.DataFrame(rejected)
clean = universal_steps(clean, log, C, D, ["who_don_listing", "who_don_records"], len(rej))
write_outputs(OUT, STEM, clean, rej, log, fmt="json")
lg = log.frame()
print(f"in={len(items)} clean={len(clean)} rejected={len(rej)} log_rows={len(lg)} dropped_cols={dropped}")
print(lg.groupby("rule").size().to_string())
pd.set_option("display.width", 220, "display.max_colwidth", 60)
print(clean[["Title", "disease_standardized", "country_standardized", "dq_flags"]].to_string())
