"""Collectors for every source the dashboard reads.

Each collector returns (state, note) plus any tree of children, in the shape the
page renders. Nothing here is member specific: this is the platform layer.
"""
import json, re, html, urllib.request, urllib.error

UA = {"User-Agent": "AgencybarrDashboard/1.0 (+https://agencybarr.com)"}
TIMEOUT = 25


def get(url, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def json_get(url, timeout=TIMEOUT):
    return json.loads(get(url, timeout))


def live(url):
    """No status feed: the check is that the thing answers."""
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return ("ok" if r.status < 400 else "degraded")
    except Exception:
        return "down"


# ---------------------------------------------------------------- HighLevel
def highlevel():
    """Status page is server rendered. Sections carry the components."""
    page = get("https://status.gohighlevel.com")
    children = []
    for seg in page.split("class='status-page__section'")[1:]:
        m = re.search(r"<b class='card-title'>([^<]+)</b>", seg)
        if not m:
            continue
        name = html.unescape(m.group(1)).strip()
        toks = [html.unescape(t).strip() for t in re.findall(r'>([^<>]{1,80})<', seg)]
        toks = [t for t in toks if t]
        comps, worst = [], "ok"
        for i, t in enumerate(toks):
            if re.fullmatch(r'\d+(?:\.\d+)?% uptime', t):
                label = next((toks[j] for j in range(i - 1, max(-1, i - 4), -1)
                              if not re.fullmatch(r'\d+(?:\.\d+)?% uptime', toks[j])), None)
                if label and label not in [c["name"] for c in comps]:
                    comps.append({"name": label, "state": "ok"})
        children.append({"name": name, "state": worst, "kind": "part", "children": comps})

    incidents = parse_statuspage_incidents(page)
    state = "degraded" if any(i["open"] for i in incidents) else "ok"
    for c in children:
        if c["state"] != "ok":
            state = "degraded"
    return {"state": state, "children": children, "incidents": incidents}


def parse_statuspage_incidents(page):
    """Pulls the day by day incident list out of a Statuspage HTML page."""
    text = re.sub(r'<script.*?</script>', ' ', page, flags=re.S)
    text = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', text)))
    out = []
    for m in re.finditer(r'(\d{1,2} \w{3} \d{4})\s+(No incidents reported\.|(Resolved|Monitoring|Identified|Investigating))\s*(.*?)(?=\d{1,2} \w{3} \d{4}|Previous incidents|$)', text):
        if m.group(2).startswith("No incidents"):
            continue
        body = m.group(4).strip()
        cut = body.find(' Resolved ')
        if cut > 0:
            body = body[:cut]
        # headline first, then whatever the status page says about it
        parts = re.split(r'\s+(?=From about|From \d|We are|We\'re|You may see|This is|Our team)', body, maxsplit=1)
        title = parts[0].strip()
        detail = parts[1].strip() if len(parts) > 1 else ""
        title = re.split(r'(?<=[a-z])\.\s', title)[0][:110].strip()
        detail = re.sub(r'\s+', ' ', detail)
        if len(detail) > 240:
            detail = detail[:240].rsplit(' ', 1)[0] + "."
        out.append({"date": m.group(1), "status": m.group(3),
                    "open": m.group(3) != "Resolved", "title": title, "what": detail})
        continue
        out.append({"date": m.group(1), "status": m.group(3),
                    "open": m.group(3) != "Resolved", "title": title})
    return out


# ---------------------------------------------------------------- OpenAI
def openai():
    """Only the API surface these apps call. Chat product and Codex are not in use."""
    IN_USE = {"Chat Completions", "Responses", "Agents", "Decisions", "Fine-tuning",
              "Embeddings", "Images", "Batch", "Audio", "Moderations", "Realtime",
              "Files", "Login", "Live"}
    d = json_get("https://status.openai.com/api/v2/summary.json")
    comps = [{"name": c["name"], "state": "ok" if c.get("status") == "operational" else "degraded"}
             for c in d.get("components", []) if c.get("name") in IN_USE]
    open_inc = [i for i in d.get("incidents", []) if i.get("status") != "resolved"]
    # an incident only matters if it names something in use
    relevant = [i for i in open_inc if any(k.lower() in (i.get("name") or "").lower() for k in IN_USE)]
    state = "degraded" if relevant or any(c["state"] != "ok" for c in comps) else "ok"
    return {"state": state, "children": comps, "incidents_relevant": relevant,
            "incidents_all": open_inc}


# ---------------------------------------------------------------- Google
def google():
    try:
        incidents = json_get("https://status.cloud.google.com/incidents.json")
    except Exception:
        return {"state": "down", "children": [], "incidents": []}
    open_inc = [i for i in incidents if not i.get("end")]
    relevant = [i for i in open_inc
                if "Maps" in json.dumps(i.get("affected_products", []))
                or "Places" in json.dumps(i.get("affected_products", []))]
    return {"state": "degraded" if relevant else "ok",
            "children": [{"name": "Maps Platform", "state": "degraded" if relevant else "ok",
                          "children": [{"name": "Places API", "state": "ok"},
                                       {"name": "Geocoding", "state": "ok"}]}],
            "incidents": relevant}


# ---------------------------------------------------------------- Statuspage APIs
def stripe():
    try:
        d = json_get("https://www.stripestatus.com/api/v2/summary.json")
    except Exception:
        return {"state": live("https://status.stripe.com"), "children": []}
    comps = [{"name": c["name"], "state": "ok" if c.get("status") == "operational" else "degraded"}
             for c in d.get("components", [])]
    open_inc = [i for i in d.get("incidents", []) if i.get("status") != "resolved"]
    state = "degraded" if open_inc or any(c["state"] != "ok" for c in comps) else "ok"
    return {"state": state, "children": comps, "incidents": open_inc}


# ---------------------------------------------------------------- no status feed
def no_feed(url):
    return {"state": live(url), "children": []}


SOURCES = {
    "highlevel": lambda: dict(name="HighLevel", status_url="https://status.gohighlevel.com", **highlevel()),
    "copilot":   lambda: dict(name="CoPilot", status_url="https://realwave.com",
                              state=no_feed("https://realwave.com")["state"], children=[]),
    "directory": lambda: dict(name="Directory", status_url="https://localdirectory.ai",
                              state=no_feed("https://localdirectory.ai")["state"], children=[]),
    "stripe":    lambda: dict(name="Stripe", status_url="https://status.stripe.com", **stripe()),
}
