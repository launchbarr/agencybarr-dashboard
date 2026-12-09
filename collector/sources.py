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
        parts = re.split(r"\s+(?=From about|From \d|We[\u2019']re|We are|You may see|This is|Our team"
                         r"|What this means|The issue|This incident|The incident)",
                         body, maxsplit=1)
        title = parts[0].strip()
        detail = parts[1].strip() if len(parts) > 1 else ""
        title = re.split(r'(?<=[a-z])\.\s', title)[0][:110].strip()
        # the status page closes every incident with advice; the summary is before it
        detail = re.split(r"\s*What this means", detail)[0].strip()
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


# ---------------------------------------------------------------- AI releases
# One card per lab an agency actually chooses between, plus one aggregate for
# the open-weight challengers, which are many and individually quiet.
CARDS = [
    ("openai",      "ChatGPT",      "OpenAI"),
    ("anthropic",   "Claude",       "Anthropic"),
    ("google",      "Gemini",       "Google"),
    ("meta",        "Muse",         "Meta"),
    ("xai",         "Grok",         "xAI"),
    ("openweights", "Open", "Weights"),
]
VENDORS = [{"key": k, "label": l, "lab": lab} for k, l, lab in CARDS]

AI_FEEDS = [
    ("openai", "https://openai.com/news/rss.xml"),
    ("google", "https://blog.google/products/gemini/rss/"),
    # Meta's own newsroom: real summaries, unlike the search feed that only
    # returns the headline plus the outlet name
    ("meta", "https://about.fb.com/news/feed/"),
    # AWS's page announces everyone's models on Bedrock, so it belongs in the aggregate
    ("openweights", "https://aws.amazon.com/about-aws/whats-new/recent/feed/"),
]

NEWS_SEARCH = [
    # OpenAI, Anthropic, Google, Meta and Amazon all publish feeds above.
    # xAI and the open-weight labs do not, so they stay on search.
    ("xai", '"xAI" OR Grok', ["xAI"]),
    ("openweights", 'DeepSeek model OR "DeepSeek V"', ["DeepSeek"]),
    ("openweights", 'Qwen Alibaba model', ["Qwen", "Alibaba"]),
    ("openweights", 'Kimi Moonshot model', ["Kimi", "Moonshot"]),
    ("openweights", 'GLM Z.ai model', ["GLM", "Z.ai"]),
    ("openweights", 'Mistral model release', ["Mistral"]),
    ("openweights", 'MiniMax model release', ["MiniMax"]),
]

MODEL_WORDS = ("gpt", "claude", "gemini", "ergo", "nova", "llama", "mistral", "qwen",
               "grok", "deepseek", "gemma", "opus", "sonnet", "haiku", "glm", "muse", "qwen",
               "o1", "o3", "o4", "kimi", "moonshot", "minimax", "astra", "sol")
RELEASE_WORDS = ("introducing", "announc", "launch", "release", "now available",
                 "generally available", "in preview", " goes ga", "unveil", "ships", "debut",
                 "meet ", "now in")
NOISE_WORDS = ("crypto", "policy", "funding", "careers", "hiring", "tutorial", "webinar",
               "podcast", "customer story", "how to", "pricing update", "partnership",
               "stock", "shares", "lawsuit", "review", "chatgpt for", "for sales",
               "release dates", "what is", "explained", "guide", "weighs", "safety",
               "risk", "revenue", "reportedly", "rumour", "rumor", "vs ", "comparison",
               "benchmark", "cheaper than", "limits", "ollama", "every ", "list of", "withhold", "surges", "firm",
               "market", "valuation", "raises $", "probe", "regulator", "antitrust",
               "investigation", "curbs", "scrutiny")


# things a lab publishes on its own site that matter even without a model in the title
SIGNAL_WORDS = ("joint statement", "statement", "safety", "alignment", "frontier",
                "research", "evaluation", "risk", "governance")
CORPORATE_NOISE = ("ipo", "public offering", "joins", "appoints", "hires", "board",
                   "funding round", "valuation", "acquires", "partnership",
                   "expands partnership", "prices")


def _looks_like_release(title, vendor_authored=False):
    t = title.lower()
    # the noise list exists to filter third party coverage, not a lab's own blog
    if not vendor_authored and any(n in t for n in NOISE_WORDS):
        return False
    has_model = any(re.search(r"\b" + re.escape(m) + r"\b", t) for m in MODEL_WORDS)
    has_release = any(r in t for r in RELEASE_WORDS)
    if has_model and has_release:
        return True
    # a lab's own blog carries weight even when the headline is not a launch,
    # but corporate housekeeping stays out
    if vendor_authored and not any(c in t for c in CORPORATE_NOISE):
        return any(sg in t for sg in SIGNAL_WORDS)
    return False


def _feed_date(s):
    import email.utils, datetime as dt
    try:
        return email.utils.parsedate_to_datetime(s).astimezone(dt.timezone.utc)
    except Exception:
        return None


def _blurb(item, limit=150):
    """The feed's own description, trimmed to a preview line."""
    d = re.search(r'<description>(.*?)</description>', item, re.S)
    if not d:
        return ""
    t = html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', d.group(1)))
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'\s*[-–]\s*[^-–]{0,40}$', '', t)   # trailing " - Source" from news
    if len(t) > limit:
        t = t[:limit].rsplit(' ', 1)[0] + "\u2026"
    return t



def _article_blurb(url, limit=150):
    """A lab's own summary of the post. og:description is often just site boilerplate."""
    try:
        x = get(url)
    except Exception:
        return ""
    BOILER = ("Anthropic is an AI safety and research company",
              "OpenAI", "leading AI research")
    candidates = []
    for m in re.finditer(r'<meta[^>]+(?:property|name)="(?:og:)?description"[^>]+content="([^"]{20,400})"', x, re.I):
        candidates.append(html.unescape(m.group(1)))
    for m in re.finditer(r'<p[^>]*>(.*?)</p>', x, re.S):
        t = html.unescape(re.sub(r'<[^>]+>', '', m.group(1)))
        candidates.append(t)
    for t in candidates:
        t = re.sub(r'\s+', ' ', t).strip()
        if len(t) < 60:
            continue
        if any(t.startswith(b) or t == b for b in BOILER):
            continue
        if t.startswith("Skip to main content") or "{" in t:
            continue
        if len(t) > limit:
            t = t[:limit].rsplit(' ', 1)[0] + "\u2026"
        return t
    return ""


def _from_feed(vendor, url, cutoff, out):
    try:
        x = get(url)
    except Exception:
        return
    for it in re.findall(r'<item\b.*?</item>', x, re.S)[:80]:
        t = re.search(r'<title>(.*?)</title>', it, re.S)
        l = re.search(r'<link>(.*?)</link>', it, re.S)
        d = re.search(r'<pubDate>(.*?)</pubDate>', it, re.S)
        if not (t and l and d):
            continue
        when = _feed_date(d.group(1).strip())
        if not when or when < cutoff:
            continue
        title = html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', t.group(1))).strip()
        if not _looks_like_release(title, vendor_authored=True):
            continue
        out.append({"vendor": vendor, "title": title, "date": when.strftime("%-d %b"),
                    "url": l.group(1).strip(), "what": preview_text(title, _blurb(it)),
                    "sort": when.isoformat()})


def _from_search(vendor, query, names, cutoff, out):
    import urllib.parse
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + "&hl=en-US&gl=US&ceid=US:en")
    try:
        x = get(url)
    except Exception:
        return
    for it in re.findall(r'<item\b.*?</item>', x, re.S)[:40]:
        t = re.search(r'<title>(.*?)</title>', it, re.S)
        l = re.search(r'<link>(.*?)</link>', it, re.S)
        d = re.search(r'<pubDate>(.*?)</pubDate>', it, re.S)
        if not (t and l and d):
            continue
        when = _feed_date(d.group(1).strip())
        if not when or when < cutoff:
            continue
        title = html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', t.group(1))).strip()
        # only what the vendor itself published: these feeds end in " - Source"
        # these labs are covered by outlets rather than their own blog, so a mention
        # plus release language is the signal; the noise list keeps explainers out
        if not any(n.lower() in title[:70].lower() for n in names):
            continue
        if not _looks_like_release(title):
            continue
        clean = re.sub(r'\s*[-\u2013]\s*[^-\u2013]{1,40}$', '', title).strip()
        out.append({"vendor": vendor, "title": clean, "date": when.strftime("%-d %b"),
                    "url": l.group(1).strip(), "what": preview_text(clean, _blurb(it)),
                    "sort": when.isoformat()})


def preview_text(title, what):
    """A blurb worth showing, or a source credit when the feed only repeats the title.

    Google News hands back "<headline> <outlet>" as the description, which adds
    nothing under a heading that already says the headline. Rather than leave the
    item bare, credit the outlet; that is true, and it is not invented copy.
    """
    if not what:
        return ""
    def norm(s):
        return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    t, w = norm(title), norm(what)
    if not t or not w:
        return what
    if w.startswith(t[:60]) or t.startswith(w[:60]):
        words = what.strip().split()
        if len(words) > 1:
            outlet = words[-1].strip(" -\u2013\u2014")
            if outlet and norm(" ".join(words[:-1])).startswith(t[:60]):
                return "Reported by " + outlet
        return ""
    return what


def ai_releases(days=21, previous=None):
    """New model launches from the vendors our members actually run on."""
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(days=days)
    out = []

    for vendor, url in AI_FEEDS:
        _from_feed(vendor, url, cutoff, out)
    for vendor, query, names in NEWS_SEARCH:
        _from_search(vendor, query, names, cutoff, out)

    # Anthropic has no feed, but its sitemap carries real URLs and dates
    try:
        sm = get("https://www.anthropic.com/sitemap.xml")
        entries = re.findall(r"<url>\s*<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", sm)
        recent = [(u, m) for u, m in entries if "/news/" in u]
        recent.sort(key=lambda p: p[1], reverse=True)
        checked = 0
        for url, mod in recent:
            if checked >= 5:
                break
            when = _feed_date(mod.replace("Z", " +0000")) or None
            if not when:
                try:
                    when = dt.datetime.fromisoformat(mod.replace("Z", "+00:00"))
                except Exception:
                    continue
            if when < cutoff:
                continue
            checked += 1
            page = get(url)
            h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) or re.search(r'property="og:title" content="([^"]+)"', page)
            if not h1:
                continue
            title = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip()
            if not _looks_like_release(title, vendor_authored=True):
                continue
            out.append({"vendor": "anthropic", "title": title,
                        "date": when.strftime("%-d %b"), "url": url,
                        "what": preview_text(title, _article_blurb(url)),
                        "sort": when.isoformat()})
    except Exception:
        pass

    seen_index = {}
    for o in out:
        o.pop("_key", None)

    dated_all = sorted([o for o in out if not o.get("undated")],
                       key=lambda o: o.get("sort", ""), reverse=True)
    # the same announcement often appears on two labs' blogs; keep one
    seen_titles, deduped = set(), []
    for o in dated_all:
        key = "".join(sorted(set(re.findall(r"[a-z]{4,}", o["title"].lower()))))
        if key in seen_titles:
            continue
        seen_titles.add(key)
        deduped.append(o)
    dated_all = deduped

    per_vendor, dated = {}, []
    for o in dated_all:
        cap = 4 if o["vendor"] == "openweights" else 2
        n = per_vendor.get(o["vendor"], 0)
        if n >= cap:
            continue
        per_vendor[o["vendor"]] = n + 1
        dated.append(o)
        if len(dated) >= 12:
            break
    undated = []
    return dated + undated, seen_index
