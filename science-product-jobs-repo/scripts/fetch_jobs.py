#!/usr/bin/env python3
"""Fetch science-industry product and project roles and write data/jobs.json.

Runs on GitHub Actions every 12 hours. Uses only the Python standard library.
API keys come from environment variables (GitHub secrets):
  RAPIDAPI_KEY                    JSearch (Google for Jobs: LinkedIn, Indeed, Glassdoor and more)
  ADZUNA_APP_ID, ADZUNA_APP_KEY   Adzuna UK (optional)
"""
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
UA = "science-product-jobs/1.0 (GitHub Actions job digest)"
NOW = datetime.now(timezone.utc)

# ---------------------------------------------------------------- helpers
def get_json(url, headers=None, timeout=40):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


TAG_RE = re.compile(r"<[^>]+>")


def strip_html(s):
    if not s:
        return ""
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", str(s)))).strip()


def to_iso(v):
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(v / 1000 if v > 1e12 else v, tz=timezone.utc).isoformat()
        s = str(v).strip()
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            d = parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).isoformat()
    except Exception:
        return None


# ---------------------------------------------------------------- sources
def src_jsearch():
    key = os.environ.get("RAPIDAPI_KEY", "").strip()
    if not key:
        raise RuntimeError("no RAPIDAPI_KEY secret set, so Google, LinkedIn, Indeed and Glassdoor listings were skipped")
    headers = {"x-rapidapi-key": key, "x-rapidapi-host": "jsearch.p.rapidapi.com"}
    searches = [(q, False) for q in CONFIG.get("jsearch_searches", [])] + \
               [(q, True) for q in CONFIG.get("jsearch_remote_searches", [])]
    out = []
    for q, remote in searches:
        p = {"query": q, "page": "1", "num_pages": "1", "country": "gb", "date_posted": "week"}
        if remote:
            p["work_from_home"] = "true"
        d = get_json("https://jsearch.p.rapidapi.com/search?" + urllib.parse.urlencode(p), headers)
        for j in d.get("data") or []:
            out.append({
                "id": "jsearch-" + str(j.get("job_id")),
                "title": j.get("job_title"),
                "company": j.get("employer_name"),
                "location": j.get("job_location") or ", ".join(x for x in [j.get("job_city"), j.get("job_country")] if x),
                "url": j.get("job_apply_link") or j.get("job_google_link"),
                "posted": j.get("job_posted_at_datetime_utc") or to_iso(j.get("job_posted_at_timestamp")),
                "tags": [j.get("job_employment_type") or ""],
                "text": j.get("job_description") or "",
                "mode_hint": "remote" if j.get("job_is_remote") else None,
                "publisher": j.get("job_publisher"),
                "country": j.get("job_country"),
                "links": [{"name": o.get("publisher"), "url": o.get("apply_link")}
                          for o in (j.get("apply_options") or []) if o and o.get("apply_link")][:5],
            })
    return out


def src_remotive():
    out = []
    for cat in ("product", "project-management"):
        d = get_json(f"https://remotive.com/api/remote-jobs?category={cat}")
        for j in d.get("jobs") or []:
            out.append({
                "id": f"remotive-{j.get('id')}", "title": j.get("title"), "company": j.get("company_name"),
                "location": j.get("candidate_required_location") or "Worldwide", "url": j.get("url"),
                "posted": j.get("publication_date"), "tags": [j.get("category") or ""] + (j.get("tags") or []),
                "text": strip_html(j.get("description")), "mode_hint": "remote", "publisher": "Remotive",
            })
    return out


def src_jobicy():
    out = []
    for q in ("product manager", "product owner", "technical project manager"):
        d = get_json("https://jobicy.com/api/v2/remote-jobs?count=100&tag=" + urllib.parse.quote(q))
        for j in d.get("jobs") or []:
            out.append({
                "id": f"jobicy-{j.get('id')}", "title": strip_html(j.get("jobTitle")),
                "company": strip_html(j.get("companyName")), "location": j.get("jobGeo") or "Anywhere",
                "url": j.get("url"), "posted": j.get("pubDate"),
                "tags": [strip_html(x) for x in (j.get("jobIndustry") or []) + (j.get("jobType") or [])],
                "text": strip_html((j.get("jobExcerpt") or "") + " " + (j.get("jobDescription") or "")),
                "mode_hint": "remote", "publisher": "Jobicy",
            })
    return out


def src_remoteok():
    d = get_json("https://remoteok.com/api?tag=product")
    out = []
    for j in d if isinstance(d, list) else []:
        if not isinstance(j, dict) or not j.get("position"):
            continue
        out.append({
            "id": f"remoteok-{j.get('id')}", "title": j.get("position"), "company": j.get("company"),
            "location": j.get("location") or "Worldwide", "url": j.get("url"), "posted": j.get("date"),
            "tags": j.get("tags") or [], "text": strip_html(j.get("description")),
            "mode_hint": "remote", "publisher": "Remote OK",
        })
    return out


def src_himalayas():
    out = []
    for q in ("product manager", "product owner", "technical project manager"):
        try:
            d = get_json("https://himalayas.app/jobs/api/search?q=" + urllib.parse.quote(q))
        except Exception:
            d = get_json("https://himalayas.app/jobs/api?limit=20")
        for j in d.get("jobs") or []:
            locs = [x if isinstance(x, str) else (x or {}).get("name", "") for x in (j.get("locationRestrictions") or [])]
            out.append({
                "id": "himalayas-" + str(j.get("guid") or j.get("applicationLink")), "title": j.get("title"),
                "company": j.get("companyName"), "location": ", ".join(x for x in locs if x) or "Worldwide",
                "url": j.get("applicationLink") or j.get("guid"), "posted": to_iso(j.get("pubDate")),
                "tags": (j.get("categories") or []) + (j.get("parentCategories") or []),
                "text": strip_html((j.get("excerpt") or "") + " " + (j.get("description") or "")),
                "mode_hint": "remote", "publisher": "Himalayas",
            })
    return out


def src_adzuna():
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        raise RuntimeError("no ADZUNA_APP_ID / ADZUNA_APP_KEY secrets set, so Adzuna was skipped")
    out = []
    for q in CONFIG.get("adzuna_searches", []):
        p = {"app_id": app_id, "app_key": app_key, "results_per_page": "50", "max_days_old": "30",
             "what_phrase": q, "what_or": CONFIG.get("adzuna_science_terms", ""), "content-type": "application/json"}
        d = get_json("https://api.adzuna.com/v1/api/jobs/gb/search/1?" + urllib.parse.urlencode(p))
        for j in d.get("results") or []:
            out.append({
                "id": f"adzuna-{j.get('id')}", "title": strip_html(j.get("title")),
                "company": (j.get("company") or {}).get("display_name", ""),
                "location": (j.get("location") or {}).get("display_name", "UK"),
                "url": j.get("redirect_url"), "posted": j.get("created"),
                "tags": [(j.get("category") or {}).get("label", "")], "text": strip_html(j.get("description")),
                "mode_hint": None, "publisher": "Adzuna", "force_elig": "uk",
            })
    return out


SOURCES = [
    ("Google Jobs via JSearch (LinkedIn, Indeed, Glassdoor and more)", "https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch", src_jsearch),
    ("Remotive", "https://remotive.com", src_remotive),
    ("Jobicy", "https://jobicy.com", src_jobicy),
    ("Remote OK", "https://remoteok.com", src_remoteok),
    ("Himalayas", "https://himalayas.app", src_himalayas),
    ("Adzuna (UK)", "https://www.adzuna.co.uk", src_adzuna),
]

# ---------------------------------------------------------------- classification
ROLES = [
    ("tpm", re.compile(r"\btech(nical)?\.?\s+product\s+manag(er|ement lead)\b", re.I)),
    ("po", re.compile(r"\bproduct\s+owner\b", re.I)),
    ("tpjm", re.compile(r"\b(tech(nical)?|it|software|digital)\s+project\s+manager\b", re.I)),
    ("pm", re.compile(r"\bproduct\s+manager\b", re.I)),
]


def kw_re(word):
    return re.compile(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", re.I)


STRONG = [(w, kw_re(w)) for w in CONFIG.get("science_keywords_strong", [])]
WEAK = [(w, kw_re(w)) for w in CONFIG.get("science_keywords_weak", [])]
UK_RE = re.compile(r"\b(uk|u\.k\.|united kingdom|england|scotland|wales|northern ireland|britain|london|gb)\b", re.I)


def classify(j):
    j["role"] = next((k for k, rx in ROLES if rx.search(j.get("title") or "")), None)
    blob = f"{j.get('title')} {j.get('location')} {j.get('text')}"
    if re.search(r"\bhybrid\b", blob, re.I):
        j["mode"] = "hybrid"
    elif j.get("mode_hint") == "remote" or re.search(r"\b(fully\s+remote|remote[-\s]first|remote|work\s+from\s+home|wfh)\b", blob, re.I):
        j["mode"] = "remote"
    else:
        j["mode"] = "onsite"

    loc = (j.get("location") or "").lower().strip()
    if j.get("force_elig"):
        j["elig"] = j["force_elig"]
    elif not loc or re.search(r"worldwide|anywhere|global|international|^remote$", loc):
        j["elig"] = "anywhere"
    elif UK_RE.search(loc) or (j.get("country") or "").upper() in ("GB", "UK"):
        j["elig"] = "uk"
    elif re.search(r"europe|emea|\beu\b|cet|gmt|bst", loc):
        j["elig"] = "europe"
    else:
        j["elig"] = "other"

    p = (j.get("publisher") or "").lower()
    j["pub"] = "linkedin" if "linkedin" in p else "indeed" if "indeed" in p else "glassdoor" if "glassdoor" in p else "other"

    hay = f"{j.get('title')} {j.get('company')} {' '.join(t for t in j.get('tags') or [] if t)} {j.get('text')}"
    strong = [w for w, rx in STRONG if rx.search(hay)]
    weak = [w for w, rx in WEAK if rx.search(hay)]
    j["sci_hits"] = (strong + weak)[:4]
    j["science"] = bool(strong) or len(weak) >= 2
    j["posted"] = to_iso(j.get("posted"))
    return j


# ---------------------------------------------------------------- main
def http_message(e):
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 429:
            return "allowance used up for now (HTTP 429), check your plan"
        if e.code in (401, 403):
            return f"key rejected (HTTP {e.code}), check the secret and your subscription"
        return f"HTTP {e.code}"
    if isinstance(e, urllib.error.URLError):
        return f"could not connect ({e.reason})"
    return str(e) or e.__class__.__name__


def main():
    seen_path = DATA / "seen.json"
    seen = json.loads(seen_path.read_text(encoding="utf-8")) if seen_path.exists() else {}
    first_run = not seen
    now_iso = NOW.isoformat()
    cutoff = NOW - timedelta(days=CONFIG.get("max_age_days", 30))

    by_key, statuses = {}, []
    for name, site, fn in SOURCES:
        try:
            raw = fn()
        except Exception as e:  # noqa: BLE001 - report every failure, keep going
            statuses.append({"name": name, "site": site, "ok": False, "msg": http_message(e)})
            print(f"[{name}] failed: {http_message(e)}", file=sys.stderr)
            continue
        kept = 0
        for r in raw:
            if not r.get("title") or not r.get("url"):
                continue
            j = classify(r)
            if not j["role"]:
                continue
            if j["posted"] and datetime.fromisoformat(j["posted"]) < cutoff:
                continue
            key = re.sub(r"[^a-z0-9|]", "", f"{j['title']}|{j.get('company') or ''}".lower())
            if key not in by_key:
                by_key[key] = j
                kept += 1
        statuses.append({"name": name, "site": site, "ok": True, "msg": f"{len(raw)} listings fetched, {kept} matched a role"})
        print(f"[{name}] {len(raw)} fetched, {kept} kept")

    if not any(s["ok"] for s in statuses):
        print("Every source failed; leaving data unchanged.", file=sys.stderr)
        sys.exit(1)

    jobs, hidden = [], 0
    for j in by_key.values():
        if j["elig"] == "other":
            hidden += 1
            continue
        first_seen = seen.get(j["id"]) or now_iso
        seen[j["id"]] = first_seen
        jobs.append({
            "id": j["id"], "title": j["title"], "company": j.get("company") or "", "location": j.get("location") or "",
            "url": j["url"], "posted": j["posted"], "role": j["role"], "mode": j["mode"], "elig": j["elig"],
            "pub": j["pub"], "publisher": j.get("publisher") or "", "science": j["science"], "sci_hits": j["sci_hits"],
            "links": [l for l in j.get("links") or [] if l["url"] != j["url"]],
            "first_seen": first_seen, "is_new": (not first_run) and first_seen == now_iso,
        })
    jobs.sort(key=lambda x: x["posted"] or "", reverse=True)

    keep_after = (NOW - timedelta(days=90)).isoformat()
    seen = {k: v for k, v in seen.items() if v >= keep_after}

    DATA.mkdir(exist_ok=True)
    (DATA / "jobs.json").write_text(json.dumps({
        "updated_at": now_iso, "sources": statuses, "hidden_other_countries": hidden, "jobs": jobs,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    seen_path.write_text(json.dumps(seen, indent=0, sort_keys=True), encoding="utf-8")
    print(f"Wrote {len(jobs)} jobs ({sum(j['is_new'] for j in jobs)} new).")


if __name__ == "__main__":
    main()
