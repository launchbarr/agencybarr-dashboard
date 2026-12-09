#!/usr/bin/env python3
"""Builds the daily dashboard payload.

Runs anywhere with Python 3 and network access: a cron, a GitHub Action, or a
serverless function. It writes one JSON file. The app only ever reads that file.
"""
import json, os, sys, datetime, urllib.request, re, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sources import highlevel, openai, google, stripe, no_feed, ai_releases, VENDORS

CHANGELOG = "https://ideas.gohighlevel.com/api/changelog/feed.rss"


def changelog_items(days=7, now=None):
    """Everything the changelog published in the window."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(days=days)
    req = urllib.request.Request(CHANGELOG, headers={"User-Agent": "AgencybarrDashboard/1.0"})
    raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")
    out = []
    for item in re.findall(r'<item>(.*?)</item>', raw, re.S):
        pub = re.search(r'<pubDate>(.*?)</pubDate>', item, re.S)
        title = re.search(r'<title>(.*?)</title>', item, re.S)
        link = re.search(r'<link>(.*?)</link>', item, re.S)
        if not (pub and title and link):
            continue
        try:
            when = datetime.datetime.strptime(pub.group(1).strip(), "%a, %d %b %Y %H:%M:%S %Z")
            when = when.replace(tzinfo=datetime.timezone.utc)
        except Exception:
            continue
        if when < cutoff:
            continue
        desc = summarise(item)
        out.append({
            "date": when.strftime("%-d %b"),
            "published": when.isoformat(),
            "title": html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', title.group(1))).strip(),
            "what": desc,
            "source": link.group(1).strip(),
        })
    return out




def summarise(item, limit=230):
    """The changelog body, minus the release preamble and the section headings."""
    d = re.search(r'<description>(.*?)</description>', item, re.S)
    if not d:
        return ""
    text = html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', d.group(1)))
    text = html.unescape(re.sub(r'<[^>]+>', ' ', text))
    text = re.sub(r'\s+', ' ', text).strip()

    # leading markdown and emoji
    text = re.sub(r'^[\s#*\u2000-\u3300\U0001F300-\U0001FAFF]+', '', text)

    # release date, when there is one
    text = re.sub(r'^\d{1,2}(?:st|nd|rd|th)?(?:\s+of)?\s+\w+(?:\s+to\s+\d{1,2}(?:st|nd|rd|th)?(?:\s+of)?\s+\w+)?,?\s+\d{4}\s*', '', text)

    # the availability line ends at a known phrase, not at a full stop
    text = re.sub(r'^.*?(?:No setup needed|Admins turn it on|No configuration needed|No action needed)\s+', '', text, count=1)

    # stop before the structured sections
    text = re.split(r"What'?s new|What’s new|\s##\s|Key changes|Summary|📌|🚀", text)[0].strip()

    out = ""
    for part in re.split(r'(?<=[.!?])\s+', text):
        if not part:
            continue
        if out and len(out) + len(part) + 1 > limit:
            break
        out = (out + " " + part).strip()
    return out


def history_block(changes, incidents, days=7):
    """One card per day that has something in it, newest first."""
    by_day = {}
    for c in changes:
        by_day.setdefault(c["date"], []).append(c)

    days_out = []
    for d in sorted(by_day, key=lambda x: -int(re.match(r"(\d+)", x).group(1))):
        days_out.append({"date": d, "kind": "changes", "items": by_day[d]})

    for i in incidents:
        if i.get("open"):
            continue
        day = i["date"].split(" ")[0] + " " + i["date"].split(" ")[1]
        found = next((x for x in days_out if x["date"] == day), None)
        entry = {"title": i["title"], "what": i.get("what", ""), "source": "https://status.gohighlevel.com"}
        if found:
            found["items"].insert(0, entry)
            found["kind"] = "mixed"
        else:
            days_out.append({"date": day, "kind": "incident", "items": [entry]})

    days_out.sort(key=lambda x: -int(re.match(r"(\d+)", x["date"]).group(1)))
    total = len(changes) + len([i for i in incidents if not i.get("open")])
    return {
        "window": "Last 7 days",
        "summary": f"{len([i for i in incidents if not i.get('open')])} incident, {total - len([i for i in incidents if not i.get('open')])} changes",
        "days": days_out,
    }


LOCAL_TZ = "America/Chicago"


def local_now(now):
    """Members read this in the morning, so the date is theirs, not UTC's."""
    try:
        from zoneinfo import ZoneInfo
        return now.astimezone(ZoneInfo(LOCAL_TZ))
    except Exception:
        return now


def greeting_for(now):
    """Weekends get a name, weekdays get the time of day."""
    if now.weekday() >= 5:
        return "Happy " + now.strftime("%A")
    hour = now.hour
    return "Morning" if hour < 12 else ("Afternoon" if hour < 17 else "Evening")



def preview_text(title, what):
    """The feed blurb, unless it is only the headline with the outlet appended."""
    if not what:
        return ""
    def norm(s):
        return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    t, w = norm(title), norm(what)
    if not t or not w:
        return what
    if w.startswith(t[:60]) or t.startswith(w[:60]):
        return ""
    return what


def today_block(changes, news_items, incidents, now):
    """What is actually new today, in the three groups the page shows.

    platform  - HighLevel changes published today (the stack the agency runs on)
    incidents - status events open now, or opened today (what a client can feel)
    releases  - AI releases published today (new capability worth knowing about)

    Every card carries its own items, because the page renders the counts and the
    panels from the same list. A count is therefore never able to disagree with
    what the panel says.
    """
    label = local_now(now).strftime("%-d %b")

    def change_rows():
        return [{"date": c["date"], "title": c["title"], "what": c.get("what", ""),
                 "source": c["source"]}
                for c in changes if c.get("date") == label]

    def incident_rows():
        rows = []
        for i in incidents:
            dated = str(i.get("date", ""))
            opened_today = dated.split(" ")[:2] == label.split(" ")
            if not i.get("open") and not opened_today:
                continue
            rows.append({"date": label,
                         "title": i.get("title", ""),
                         "what": i.get("what", ""),
                         "source": "https://status.gohighlevel.com"})
        return rows

    def release_rows():
        return [{"date": n["date"], "title": n["title"],
                 "what": preview_text(n["title"], n.get("what", "")),
                 "source": n["url"]}
                for n in news_items if n.get("date") == label]

    cards = [
        {"key": "agency", "label": "Platform", "items": change_rows()},
        {"key": "client", "label": "Incidents", "items": incident_rows()},
        {"key": "new", "label": "Releases", "items": release_rows()},
    ]
    for c in cards:
        c["count"] = len(c["items"])
    return {"cards": cards}


def content_hash(payload):
    """Fingerprint of everything a reader would notice, ignoring timestamps."""
    import hashlib
    relevant = {
        "status": payload["status"],
        "sources": payload["sources"],
        "today": payload.get("today"),
        "history": payload["history"],
        "news": payload.get("news", {}).get("items", []),
    }
    return hashlib.sha256(json.dumps(relevant, sort_keys=True, default=str).encode()).hexdigest()[:16]


def unchanged(new, path):
    """True when the file on disk already says the same thing, same day."""
    try:
        with open(path) as f:
            old = json.load(f)
    except Exception:
        return False
    return (old.get("content_hash") == new.get("content_hash")
            and old.get("date_label") == new.get("date_label"))


def build():
    now = datetime.datetime.now(datetime.timezone.utc)
    hl = highlevel()
    oa = openai()
    gg = google()
    st = stripe()

    copilot_live = no_feed("https://realwave.com")["state"]
    directory_live = no_feed("https://localdirectory.ai")["state"]

    def worst(*states):
        for s in states:
            if s in ("down", "degraded"):
                return s
        return "ok"

    sources = [
        {"key": "highlevel", "name": "HighLevel", "status_url": "https://status.gohighlevel.com", "logo": "logos/highlevel.png",
         "state": hl["state"], "self": "HighLevel", "children": hl["children"]},
        {"key": "copilot", "name": "CoPilot", "status_url": "https://realwave.com", "logo": "logos/realwave.png",
         "state": worst(copilot_live, oa["state"]), "self": "Real Wave",
         "children": [
             {"name": "OpenAI", "state": oa["state"], "external": True, "status_url": "https://status.openai.com",
              "children": oa["children"]},
             {"name": "Google Drive", "state": no_feed("https://drive.google.com")["state"], "external": True},
             {"name": "CloseBot", "state": "ok", "external": True},
             {"name": "Heygen", "state": "ok", "external": True},
             {"name": "Gamma", "state": "ok", "external": True},
             {"name": "Synthflow", "state": "ok", "external": True},
             {"name": "Open Art", "state": "ok", "external": True},
         ]},
        {"key": "directory", "name": "Directory", "status_url": "https://localdirectory.ai", "logo": "logos/directory.png",
         "state": worst(directory_live, oa["state"], gg["state"]), "self": "Local Directory AI",
         "children": [
             {"name": "OpenAI", "state": oa["state"], "external": True, "status_url": "https://status.openai.com",
              "children": oa["children"]},
             {"name": "Google", "state": gg["state"], "external": True, "status_url": "https://status.cloud.google.com",
              "children": gg["children"]},
             {"name": "Resend", "state": no_feed("https://status.resend.com")["state"], "external": True},
             {"name": "Anthropic", "state": no_feed("https://status.claude.com")["state"], "external": True},
         ]},
        {"key": "stripe", "name": "Stripe", "status_url": "https://status.stripe.com", "logo": "logos/stripe.png",
         "state": st["state"], "self": "Stripe", "children": st.get("children", [])},
    ]

    changes = changelog_items()
    open_incidents = [i for i in hl.get("incidents", []) if i.get("open")]
    open_incidents += oa.get("incidents_relevant", [])

    # collected first: Today and the AI section render from the same lists, so the
    # payload cannot claim a count the page has no items for
    try:
        with open("dashboard.json") as f:
            previous = json.load(f)
    except Exception:
        previous = {}
    news, seen = ai_releases(days=7, previous=previous)

    state = worst(*[s["state"] for s in sources])
    payload = {
        "generated_at": now.isoformat(),
        "date_label": local_now(now).strftime("%a %-d %b"),
        "greeting": greeting_for(local_now(now)),
        "status": {
            "state": state,
            "label": "Online" if state == "ok" else ("Degraded" if state == "degraded" else "Down"),
            "open_incidents": len(open_incidents),
        },
        "sources": sources,
        "today": today_block(changes, news, hl.get("incidents", []), now),
        "history": history_block(changes, hl.get("incidents", [])),
        "news": {"window": "Last 7 days", "vendors": VENDORS, "items": news, "seen": seen},
    }

    payload["content_hash"] = content_hash(payload)
    return payload


if __name__ == "__main__":
    out = build()
    path = sys.argv[1] if len(sys.argv) > 1 else "dashboard.json"
    if "--skip-if-same" in sys.argv and unchanged(out, path):
        print(f"unchanged, {path} left alone")
        sys.exit(0)
    with open(path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"wrote {path}")
    days = out["history"]["days"]
    print(f"state={out['status']['label']} sources={len(out['sources'])} "
          f"days={len(days)} incidents={out['status']['open_incidents']}")
