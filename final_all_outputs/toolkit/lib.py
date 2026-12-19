"""Shared cleaning toolkit. Rules live in config/*.csv so later files reuse them."""
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd
import pycountry
from rapidfuzz import fuzz, process
from unidecode import unidecode

BASE = Path(__file__).resolve().parent
CFG = BASE / "config"

# ---------------------------------------------------------------- text basics
def clean_ws(s: str) -> str:
    """NFC-normalise, turn NBSP/zero-width chars into plain spaces, collapse runs, trim."""
    s = unicodedata.normalize("NFC", str(s))
    s = s.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", s).strip()


def norm_key(s: str) -> str:
    s = unidecode(str(s)).lower().replace("&", " and ")
    s = re.sub(r"['’`]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    s = re.sub(r"^the | the$", "", s)
    s = re.sub(r"\bst\b", "saint", s)
    return s


def read_csv(path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)


# ----------------------------------------------------------------- log + rejects
class Log:
    COLS = ["dataset", "source_row", "key", "field", "action", "rule", "old_value",
            "new_value", "method", "confidence", "note"]

    def __init__(self, dataset):
        self.dataset, self.rows = dataset, []

    def add(self, source_row, key, field, action, rule, old="", new="", method="",
            confidence="", note=""):
        self.rows.append([self.dataset, source_row, key, field, action, rule, old, new,
                          method, confidence, note])

    def frame(self):
        return pd.DataFrame(self.rows, columns=self.COLS)


# -------------------------------------------------------------- manual exceptions
def family(stem):
    """world_bank_countries_json -> world_bank_countries ; manifest_2 -> manifest ; who_gho_..._json_3 -> who_gho_..."""
    return re.sub(r"(_json)?(_\d+)?$", "", stem)


def load_exceptions(*datasets):
    df = read_csv(CFG / "manual_exceptions.csv")
    fams = {family(d) for d in datasets} | set(datasets)
    df = df[df.dataset.isin(fams)]
    out = {}
    for r in df.to_dict("records"):
        out.setdefault((r["key_field"], r["key_value"]), []).append(r)
    return out


# --------------------------------------------------------------------- countries
NAME_OVERRIDES = {
    "BOL": "Bolivia", "BRN": "Brunei", "COD": "Democratic Republic of the Congo",
    "COG": "Republic of the Congo", "CZE": "Czechia", "FSM": "Micronesia", "IRN": "Iran",
    "KOR": "South Korea", "PRK": "North Korea", "LAO": "Laos", "MDA": "Moldova",
    "RUS": "Russia", "SYR": "Syria", "TWN": "Taiwan", "TZA": "Tanzania", "VEN": "Venezuela",
    "VNM": "Vietnam", "PSE": "Palestine", "TUR": "Turkey", "VGB": "British Virgin Islands",
    "VIR": "US Virgin Islands", "MAF": "Saint Martin (French part)", "SXM": "Sint Maarten (Dutch part)",
    "PRI": "Puerto Rico", "HKG": "Hong Kong", "MAC": "Macao", "NRU": "Nauru", "SWZ": "Eswatini",
    "MKD": "North Macedonia", "CPV": "Cabo Verde", "FLK": "Falkland Islands", "VAT": "Vatican City",
    "BHS": "Bahamas", "GMB": "Gambia", "CIV": "Cote d'Ivoire", "TLS": "Timor-Leste",
    "USA": "United States", "GBR": "United Kingdom", "ARE": "United Arab Emirates",
    "SOM": "Somalia", "YEM": "Yemen", "EGY": "Egypt", "KGZ": "Kyrgyzstan", "SVK": "Slovakia",
}
CUSTOM_COUNTRIES = {"CHI": "Channel Islands", "XKX": "Kosovo"}
# aliases that must not be searched for inside free text (they collide with ordinary words/places)
TEXT_SCAN_EXCLUDE = {"georgia", "jersey", "guinea bissau x"}


class Countries:
    AUTO_SCORE, AUTO_GAP = 88, 6

    def __init__(self):
        self.canon = dict(CUSTOM_COUNTRIES)
        self.alias = {}      # norm_key -> iso3 | AMBIGUOUS
        self.forms = {}      # display form -> iso3 (for scanning free text)
        self.codes = {}
        for c in pycountry.countries:
            name = NAME_OVERRIDES.get(c.alpha_3) or getattr(c, "common_name", None) or c.name
            self.canon[c.alpha_3] = unidecode(name)
            self.codes[c.alpha_2], self.codes[c.alpha_3] = c.alpha_3, c.alpha_3
            for f in {c.name, getattr(c, "official_name", None), getattr(c, "common_name", None)}:
                if f:
                    self._add(f, c.alpha_3)
        for iso, nm in self.canon.items():
            self._add(nm, iso)
        for r in read_csv(CFG / "country_aliases.csv").to_dict("records"):
            self._add(r["alias"], r["iso3"], force=True)
        self.codes.update({"XK": "XKX", "XKX": "XKX", "CHI": "CHI", "JG": "CHI"})
        self.keys = list(self.alias)
        forms = sorted((f for f in self.forms if norm_key(f) not in TEXT_SCAN_EXCLUDE
                        and self.alias.get(norm_key(f)) not in (None, "AMBIGUOUS") and len(f) > 2),
                       key=len, reverse=True)
        self._scan = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(f) for f in forms) + r")(?![A-Za-z])")

    def _add(self, form, iso3, force=False):
        k = norm_key(form)
        if not k:
            return
        if force or k not in self.alias:
            self.alias[k] = iso3
        if iso3 != "AMBIGUOUS":
            for v in {form, unidecode(form), form.replace("'", "’")}:
                self.forms.setdefault(v, iso3)

    def name(self, iso3):
        return self.canon.get(iso3, "")

    def resolve(self, value):
        """-> dict(iso3, method, score, note). method: exact|code|fuzzy_auto|ambiguous|unresolved|empty."""
        v = clean_ws(value)
        if not v:
            return dict(iso3="", method="empty", score=0, note="")
        k = norm_key(v)
        if k in self.alias:
            iso = self.alias[k]
            if iso == "AMBIGUOUS":
                return dict(iso3="", method="ambiguous", score=100, note="alias is deliberately ambiguous")
            return dict(iso3=iso, method="exact", score=100, note="")
        if v.isupper() and v in self.codes:
            return dict(iso3=self.codes[v], method="code", score=100, note="")
        hits = process.extract(k, self.keys, scorer=fuzz.ratio, limit=8)
        best, seen = [], set()
        for key, score, _ in hits:
            iso = self.alias[key]
            if iso not in seen and iso != "AMBIGUOUS":
                seen.add(iso)
                best.append((iso, score, key))
        if best:
            top = best[0]
            gap = top[1] - (best[1][1] if len(best) > 1 else 0)
            sugg = "; ".join(f"{self.name(i)} ({s:.0f})" for i, s, _ in best[:3])
            if top[1] >= self.AUTO_SCORE and gap >= self.AUTO_GAP:
                return dict(iso3=top[0], method="fuzzy_auto", score=round(top[1], 1),
                            note=f"matched '{top[2]}'; next best gap {gap:.0f}; candidates: {sugg}")
            return dict(iso3="", method="unresolved", score=round(top[1], 1), note=f"suggestions: {sugg}")
        return dict(iso3="", method="unresolved", score=0, note="")

    def scan_text(self, text):
        """Count countries named in free text (case-sensitive, longest form first, bare 'Congo' skipped)."""
        cnt = Counter()
        for m in self._scan.finditer(text):
            cnt[self.alias[norm_key(m.group(1))]] += 1
        return cnt


# --------------------------------------------------------------------- diseases
class Diseases:
    def __init__(self):
        self.rules = []
        for i, r in enumerate(read_csv(CFG / "disease_synonyms.csv").to_dict("records")):
            self.rules.append((re.compile(r["pattern"], re.I), r["canonical"], r["group"], float(r["weight"]), i))
        self.group = {c: g for _, c, g, _, _ in self.rules}

    def scores(self, text):
        sc = Counter()
        for rx, canon, grp, w, _ in self.rules:
            n = len(rx.findall(text))
            if n:
                sc[canon] += n * w
        return sc

    def best(self, text):
        sc = self.scores(text)
        if not sc:
            return "", ""
        order = {c: i for _, c, _, _, i in self.rules}
        canon = sorted(sc, key=lambda c: (-sc[c], order[c]))[0]
        return canon, self.group[canon]

    def tags(self, text):
        """All canonical diseases mentioned, in rule order (used for catalogue tagging)."""
        seen = []
        for rx, canon, grp, w, _ in self.rules:
            if rx.search(text) and canon not in seen:
                seen.append(canon)
        return seen


def snake(c):
    c = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(c))
    return re.sub(r"[^0-9a-zA-Z]+", "_", c).strip("_").lower()


def standardize(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    """One output layout for every file: snake_case headers, true/false booleans,
    empty string for nulls, dq_flags and source_row as the last two columns of clean files."""
    df = df.copy()
    df.columns = [snake(c) for c in df.columns]
    for c in df.columns:
        if df[c].dtype == bool or set(df[c].astype(str).unique()) <= {"True", "False"} and len(df):
            df[c] = df[c].astype(str).str.lower()
    df = df.fillna("")
    if kind == "clean":
        if "review_reasons" in df:
            df["dq_flags"] = df.pop("review_reasons")
        for c in ("dq_flags", "source_row"):
            if c not in df:
                df[c] = ""
        df = df[[c for c in df.columns if c not in ("dq_flags", "source_row")] + ["dq_flags", "source_row"]]
    return df


NUMERIC = {"source_row", "countries_in_text_n", "near_duplicate_score", "publication_year", "latitude", "longitude"}


def to_records(df: pd.DataFrame):
    """DataFrame -> list of dicts with real JSON types: null, true/false, numbers."""
    out = []
    for rec in df.to_dict("records"):
        r = {}
        for k, v in rec.items():
            if v == "" or v is None:
                r[k] = None
            elif v in ("true", "false"):
                r[k] = v == "true"
            elif k in NUMERIC:
                try:
                    r[k] = int(v) if re.fullmatch(r"-?\d+", str(v)) else float(v)
                except ValueError:
                    r[k] = v
            else:
                r[k] = v
        out.append(r)
    return out


def universal_steps(df, log, C, D, datasets, n_rejected, srow="source_row"):
    """Run ALL cleaning steps over EVERY text field of the file, whatever the file is about, and record each step's result."""
    text_cols = [c for c in df.columns if df[c].map(lambda v: isinstance(v, str)).any() and c not in ("dq_flags",)]
    sc_c, sc_i, sc_f, sc_d = [], [], [], []
    cells = short = n_c = n_f = n_d = 0
    for idx, row in df.iterrows():
        cnt, ds, fz = Counter(), [], []
        for c in text_cols:
            v = row[c]
            if not isinstance(v, str) or not v:
                continue
            cells += 1
            for iso, n in C.scan_text(v).items():
                cnt[iso] += n
            for d in D.tags(v):
                if d not in ds:
                    ds.append(d)
            if 4 <= len(v) <= 40 and len(v.split()) <= 4 and re.fullmatch(r"[A-Za-z' .,()\-]+", v):
                short += 1
                r = C.resolve(v)
                if r["method"] == "fuzzy_auto":
                    fz.append(f"{v} -> {C.name(r['iso3'])}")
                    log.add(row.get(srow, idx), "", c, "fuzzy matched (not applied)", "ALL-02 fuzzy match on short text field",
                            v, C.name(r["iso3"]), "fuzzy_auto", "medium", r["note"])
        key = row.get(srow, idx)
        if cnt:
            n_c += 1
        if fz:
            n_f += 1
        if ds:
            n_d += 1
        sc_c.append("; ".join(C.name(i) for i, _ in cnt.most_common(8)) or None)
        sc_i.append("; ".join(i for i, _ in cnt.most_common(8)) or None)
        sc_f.append("; ".join(fz) or None)
        sc_d.append("; ".join(ds) or None)
    df = df.copy()
    df["scan_countries"], df["scan_country_iso3"], df["scan_fuzzy_countries"], df["scan_diseases"] = sc_c, sc_i, sc_f, sc_d
    rows_n = len(df)
    exc_avail = len(read_csv(CFG / "manual_exceptions.csv").query("dataset in @fams")) if (fams := {family(d) for d in datasets} | set(datasets)) else 0
    exc_done = sum(1 for r in log.rows if str(r[5]).startswith("EXC-"))
    log.add(0, "-", "all text fields", "step run", "STEP-RUN 1 standardize country names",
            note=f"{cells} text cells scanned in {len(text_cols)} columns; {n_c} of {rows_n} rows name a country; canonical names + ISO3 in scan_countries/scan_country_iso3")
    log.add(0, "-", "all text fields", "step run", "STEP-RUN 2 fuzzy matching",
            note=f"{short} short text cells fuzzy-tested against country names (accept >= {C.AUTO_SCORE} and gap >= {C.AUTO_GAP}); {n_f} rows had a fuzzy hit")
    log.add(0, "-", "all text fields", "step run", "STEP-RUN 3 disease synonyms",
            note=f"{n_d} of {rows_n} rows mention a disease; canonical names in scan_diseases")
    log.add(0, "-", "manual_exceptions.csv", "step run", "STEP-RUN 4 manual exceptions",
            note=f"{exc_avail} exception entries exist for this dataset; {exc_done} applied in this run")
    log.add(0, "-", "rows", "step run", "STEP-RUN 5 rejected rows and decisions",
            note=f"{n_rejected} rows rejected; {len(log.rows) + 1} log entries (including this one)")
    return df


def write_outputs(outdir: Path, stem: str, clean: pd.DataFrame, rejected: pd.DataFrame, log: Log, fmt="csv"):
    import json
    outdir.mkdir(parents=True, exist_ok=True)
    for name, frame, kind in (("clean", clean, "clean"), ("rejected", rejected, "rejected"), ("cleaning_log", log.frame(), "log")):
        df = standardize(frame, kind)
        if fmt == "json":
            payload = {"dataset": stem, "kind": name, "record_count": len(df), "value": to_records(df)}
            (outdir / f"{stem}_{name}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            df.to_csv(outdir / f"{stem}_{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
