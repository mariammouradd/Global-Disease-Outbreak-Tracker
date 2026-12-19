import calendar
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from lib import Countries, Diseases, Log, clean_ws, load_exceptions, read_csv, universal_steps, write_outputs

SRC, OUT = sys.argv[1], Path(sys.argv[2])
DS = STEM = "who_don_records"
C, D, log, exc = Countries(), Diseases(), Log(DS), load_exceptions(DS)
raw = read_csv(SRC)
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
POLIO_DETAIL = re.compile(r"(circulating vaccine-derived poliovirus type \d|wild poliovirus type \d)", re.I)
BOILER = re.compile(r"^(See all DONs related to this event\s*)?(Read more about\s*)?", re.I)


def url_date(url):
    """-> (date or None, year or None) taken from the URL slug."""
    slug = url.rstrip("/").split("/")[-1]
    m = re.match(r"(\d{4})_(\d{2})_(\d{2})", slug)
    if m:
        return pd.Timestamp(int(m[1]), int(m[2]), int(m[3])).date(), int(m[1])
    m = re.match(r"(\d{1,2})-([a-z]+)-(\d{4})", slug)
    if m and m[2] in MONTHS:
        return pd.Timestamp(int(m[3]), MONTHS[m[2]], int(m[1])).date(), int(m[3])
    m = re.match(r"(\d{4})-?DON\d+", slug, re.I)
    return (None, int(m[1])) if m else (None, None)


rows, rejected, seen_urls = [], [], set()
for i, r in enumerate(raw.to_dict("records")):
    sr, key = i + 2, r["url"]
    flags, reasons = [], []

    def reject(rule, why):
        rejected.append({**r, "source_row": sr, "reject_rule": rule, "reason": why})
        log.add(sr, key, "row", "rejected", rule, note=why)

    # ---- R1/R2/R5: structural checks
    if not r["url"].strip():
        reject("ROW-01", "blank url"); continue
    if r["url"] in seen_urls:
        reject("ROW-02", "duplicate url (first occurrence kept)"); continue
    seen_urls.add(r["url"])

    # ---- article text: whitespace + scraped navigation boilerplate
    text = clean_ws(r["article_text"])
    t2 = BOILER.sub("", text).strip()
    if t2 != text:
        log.add(sr, key, "article_text", "stripped", "TXT-01 removed scraped boilerplate lead-in",
                text[:45], "(removed)")
    text = t2
    if len(text) < 50:
        reject("ROW-03", "article_text empty or shorter than 50 characters"); continue

    # ---- title: dash/whitespace standardisation, split into label + country part
    title = clean_ws(r["title"]).replace(" – ", " - ").replace(" — ", " - ")
    if title != r["title"]:
        log.add(sr, key, "title", "standardised", "TITLE-01 en dash/whitespace to ' - '", r["title"], title)
    head, _, tail = title.rpartition(" - ")

    # ---- disease_candidate: field sometimes holds a year instead of a disease
    cand = clean_ws(r["disease_candidate"])
    year_candidate = ""
    if re.fullmatch(r"\d{4}", cand):
        year_candidate, cand_disease = cand, ""
        log.add(sr, key, "disease_candidate", "moved", "DIS-01 year stored in disease field",
                cand, f"year_candidate={cand}", note="disease derived from title/text instead")
    else:
        cand_disease = cand
    disease, group, dsrc = "", "", ""
    for src_name, s in (("candidate", cand_disease),
                        ("title", head if not re.fullmatch(r"\d{4}", head) else "")):
        d, g = D.best(s) if s else ("", "")
        if d:
            disease, group, dsrc = d, g, src_name
            break
    text_disease, _ = D.best(text)
    if not disease and text_disease:
        disease, group, dsrc = text_disease, D.group[text_disease], "article_text"
    if disease and dsrc != "candidate" or (disease and cand_disease and disease != cand_disease):
        log.add(sr, key, "disease", "standardised" if cand_disease else "derived", "DIS-02 synonym rules",
                cand_disease or "(none; was year)", disease, dsrc, "high" if dsrc != "article_text" else "medium")
    dm = None
    for s in (cand_disease, head, text[:3000]):
        dm = POLIO_DETAIL.search(s or "")
        if dm:
            break
    detail = dm[1][0].upper() + dm[1][1:].lower() if (dm and disease == "Poliomyelitis") else ""
    disease_conf = "high" if dsrc in ("candidate", "title") else "medium"
    for e in exc.get(("url", key), []):
        if e["field"] == "disease":
            log.add(sr, key, "disease", "manual exception", "EXC-01", disease or "(unresolved)",
                    e["new_value"], "manual", e["confidence"], f'{e["reason"]} | {e["evidence"]}')
            disease, group, dsrc, disease_conf = e["new_value"], D.group.get(e["new_value"], ""), "manual", e["confidence"]
            if e["confidence"] != "high":
                reasons.append("disease_manual_low_confidence")
    if not disease:
        reject("DIS-03", "no disease could be resolved from candidate, title, text or exceptions"); continue
    if text_disease and text_disease != disease and dsrc != "manual":
        reasons.append("disease_text_conflict")
        log.add(sr, key, "disease", "flagged", "DIS-04 article text points to a different disease",
                disease, text_disease)

    # ---- country: exact -> fuzzy -> manual exception
    ccand = clean_ws(r["country_candidate"])
    res = C.resolve(ccand)
    iso, cmethod, cconf = res["iso3"], res["method"], "high"
    if cmethod == "fuzzy_auto":
        cconf = "medium"
        log.add(sr, key, "country_candidate", "fuzzy matched", "CTRY-02 fuzzy match", ccand, C.name(iso),
                "fuzzy_auto", cconf, res["note"])
    for e in exc.get(("url", key), []):
        if e["field"] == "country":
            new = C.resolve(e["new_value"])["iso3"]
            log.add(sr, key, "country", "manual exception", "EXC-01", f"{ccand} ({C.name(iso) or res['method']})",
                    C.name(new), "manual", e["confidence"], f'{e["reason"]} | {e["evidence"]}')
            iso, cmethod, cconf = new, "manual", e["confidence"]
    if not iso:
        reject("CTRY-03", f"country '{ccand}' not resolvable ({res['method']}; {res['note']})"); continue
    country = C.name(iso)
    if cmethod in ("exact", "code") and country != ccand:
        log.add(sr, key, "country_candidate", "standardised", "CTRY-01 canonical country name", ccand, country,
                cmethod, "high")

    # ---- title country vs candidate, and candidate vs what the article actually names
    tres = C.resolve(tail) if tail else {"iso3": ""}
    if tres["iso3"] and tres["iso3"] != iso:
        reasons.append("title_country_differs")
        log.add(sr, key, "country", "flagged", "CTRY-04 title country differs from final country",
                C.name(tres["iso3"]), country)
    cnt = C.scan_text(text)
    n_distinct = len(cnt)
    top = cnt.most_common(1)[0] if cnt else None
    if not cnt:
        check = "no_countries_in_text"
    elif cnt[iso] and cnt[iso] == top[1]:
        check = "match_top"
    elif cnt[iso]:
        check = "mentioned_not_top"
    else:
        check = "not_in_text"
    multi = n_distinct >= 4
    if check in ("not_in_text", "no_countries_in_text"):
        reasons.append(f"country_{check}")
    if check == "mentioned_not_top":
        reasons.append("country_mentioned_not_top")
    if multi:
        reasons.append("multi_country_article")

    # ---- dates
    ud, uy = url_date(r["url"])
    rawd = pd.to_datetime(r["publication_date_raw"], utc=True, errors="coerce")
    raw_date = rawd.date() if pd.notna(rawd) else None
    if ud:
        pub, psrc, pyear = ud, "url", ud.year
        if raw_date != ud:
            log.add(sr, key, "publication_date", "replaced", "DATE-02 raw timestamp is a crawl/revision date",
                    r["publication_date_raw"], str(ud), "url slug", "high")
    elif uy and raw_date and raw_date.year == uy:
        pub, psrc, pyear = raw_date, "raw (year agrees with url)", uy
    elif uy:
        pub, psrc, pyear = None, "url year only", uy
        log.add(sr, key, "publication_date", "blanked", "DATE-03 raw timestamp year differs from DON id year",
                r["publication_date_raw"], "", "url id", "medium", f"publication_year={uy} kept")
    else:
        pub, psrc, pyear = raw_date, "raw", (raw_date.year if raw_date else None)
    if year_candidate and pyear and int(year_candidate) != pyear:
        reasons.append("title_year_differs_from_url_year")
        log.add(sr, key, "year_candidate", "flagged", "DATE-04 title year differs from URL year",
                year_candidate, pyear, note="URL year used for publication_year")

    row = {
        "source": clean_ws(r["source"]), "url": r["url"].strip(), "title": title,
        "publication_date_raw": r["publication_date_raw"], "publication_date": str(pub) if pub else "",
        "publication_year": pyear or "", "date_source": psrc, "year_candidate": year_candidate,
        "disease_candidate_raw": r["disease_candidate"], "disease_candidate": disease,
        "disease_group": group, "disease_detail": detail, "disease_source": dsrc, "disease_confidence": disease_conf,
        "country_candidate_raw": r["country_candidate"], "country_candidate": country, "iso3": iso,
        "country_source": cmethod, "country_confidence": cconf, "country_text_check": check,
        "text_top_country": C.name(top[0]) if top else "", "countries_in_text_n": n_distinct,
        "review_flag": bool(reasons), "review_reasons": ";".join(sorted(set(reasons))),
        "source_row": sr, "article_text": text,
    }
    rows.append(row)

clean = pd.DataFrame(rows)
rej = pd.DataFrame(rejected, columns=list(raw.columns) + ["source_row", "reject_rule", "reason"])
clean = universal_steps(clean, log, C, D, [DS], len(rej))
write_outputs(OUT, STEM, clean, rej, log)
lg = log.frame()
print(f"in={len(raw)} clean={len(clean)} rejected={len(rej)} log_rows={len(lg)}")
print(lg.groupby("rule").size().to_string())
pd.set_option("display.width", 250, "display.max_colwidth", 60)
print(clean[["source_row", "title", "disease_candidate", "country_candidate", "publication_date", "date_source",
             "country_text_check", "text_top_country", "countries_in_text_n", "review_reasons"]].to_string())
