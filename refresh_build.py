#!/usr/bin/env python3
# Rebuild the tasks dashboard page from live todos, preserving the published
# layout: the previous page (repo index.html) is the base, and only the
# data-driven sections are regenerated. Sanitizes before writing.
import json, re, sys, html, datetime
from zoneinfo import ZoneInfo

REPO_PAGE = "/home/sandbox/hassan-tasks-repo/index.html"
OUT_PATHS = ["/downloads/hassan-dashboard/index.html", REPO_PAGE]
OPEN_PATH = "/tmp/open.json"
DONE_PATH = "/tmp/done.json"
NOW = datetime.datetime.now(ZoneInfo("Africa/Cairo"))

AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MONTHS = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
             7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر"}

CUR = r"(?:جنيه|جنية|ج\.م|ريال|دولار|درهم|يورو|دينار|ليرة|£|\$|€)"
MULT = r"(?:ألف|آلاف|مليون|ملايين|مليار)"
NUM = r"[0-9٠-٩][0-9٠-٩.,٫\u066b]*"


def sanitize(text: str) -> str:
    """Never let money amounts, contact details or sensitive numbers reach the page."""
    s = text
    s = re.sub(NUM + r"\s*" + MULT + r"?\s*" + CUR, " ", s)          # ٢٥٠ ألف جنيه
    s = re.sub(CUR + r"\s*" + NUM + r"\s*" + MULT + r"?", " ", s)     # جنيه ٢٥٠ ألف
    s = re.sub(r"\b" + NUM + r"\s*" + MULT + r"\b", " ", s)           # ٢٥٠ ألف
    s = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", " ", s)                    # emails
    s = re.sub(r"\b[0-9]{7,}\b", " ", s)                              # long latin digit runs
    s = re.sub(r"[٠-٩]{2,}", " ", s)                                  # multi-digit arabic numerals
    s = re.sub(r"(?:كلمة السر|الباسورد|باسورد)\s*[:：]?\s*\S+", " ", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\s*ب(?:ميزانية|سعر|قيمة|ثمن|مبلغ)\s*$", "", s)
    # tidy leftovers where a stripped number left broken punctuation
    s = re.sub(r"[\(（]\s*[\)）]", "", s)                    # empty parens
    s = re.sub(r"[\(（][^)）\w]*[\)）]", "", s)             # parens with only punctuation left
    s = re.sub(r"[\(（]\s+", "(", s)                          # "( ديسمبر" -> "(ديسمبر"
    s = re.sub(r"\s+[\)）]", ")", s)
    s = re.sub(r"\s*([/+،,])(?:\s*[/+،,])+", r"\1", s)       # "٤/٤/ " -> "٤/٤"
    s = re.sub(r"\s*([/+،,])\s*$", "", s)                     # trailing separator
    s = re.sub(r"\s+[+,،]\s+", " ", s)                       # lone "+" left between words
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip(" -–—·,;/+")


def check_clean(page: str) -> None:
    bad = [r"[0-9٠-٩]+\s*" + CUR, CUR + r"\s*[0-9٠-٩]", r"[\w.+-]+@[\w-]+\.[\w.]+"]
    for pat in bad:
        m = re.search(pat, page)
        if m:
            raise SystemExit("sanitize failed: %r" % m.group(0))


def stamp(dt: datetime.datetime) -> str:
    h = dt.hour % 12 or 12
    return "%s %d %s %d – %d:%02d %s" % (
        AR_DAYS[dt.weekday()], dt.day, AR_MONTHS[dt.month], dt.year, h, dt.minute,
        "ص" if dt.hour < 12 else "م")


AGE_RE = re.compile(r"(\d+)\s+(minute|hour|day|week|month)", re.I)


def day_of(row: str):
    """Day bucket for a todo row: minute ages count as today, hours and longer are subtracted from now."""
    m = AGE_RE.search(row or "")
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).lower()
    if unit == "minute":
        return NOW.date()
    if unit == "hour":
        return (NOW - datetime.timedelta(hours=n)).date()
    days = {"day": n, "week": 7 * n, "month": 30 * n}[unit]
    return (NOW - datetime.timedelta(days=days)).date()


def main() -> None:
    base = open(REPO_PAGE, encoding="utf-8").read()
    open_todos = json.load(open(OPEN_PATH, encoding="utf-8"))["todos"]
    done_todos = json.load(open(DONE_PATH, encoding="utf-8"))["todos"]

    waiting = [sanitize(t["title"]) for t in open_todos if t.get("owner") == "user"]
    mine = [sanitize(t["title"]) for t in open_todos if t.get("owner") != "user"]
    waiting = [w for w in waiting if w]
    mine = [m for m in mine if m]

    days = {}
    for t in done_todos:
        d = day_of(t.get("row", ""))
        if d is None:
            continue
        title = sanitize(t["title"])
        if not title:
            continue
        days.setdefault(d, []).append(title)

    sched_count = len(re.findall(r"<tr><td class=\"t\">", base.split('<section id="sched">')[1].split("</section>")[0]))
    st = stamp(NOW)

    stats = ('<div class="stats">\n'
             '    <div class="stat"><b>%d</b><span>مهمة منجزة</span></div>\n'
             '    <div class="stat"><b>%d</b><span>مهمة مفتوحة</span></div>\n'
             '    <div class="stat"><b>%d</b><span>مواعيد ثابتة</span></div>\n'
             '  </div>') % (len(done_todos), len(open_todos), sched_count)

    open_html = ['<section id="open">',
                 '  <h2><span class="dot"></span>المهام المفتوحة</h2>',
                 '  <div class="card">']
    if waiting:
        open_html.append('    <h3>🧭 مستنية منك</h3>')
        open_html.append('    <ul>' + "".join("<li>%s</li>\n" % html.escape(w) for w in waiting).rstrip("\n") + '</ul>')
    if mine:
        open_html.append('    <h3>⚙️ شغالة عندي</h3>')
        open_html.append('    <ul>' + "".join("<li>%s</li>\n" % html.escape(m) for m in mine).rstrip("\n") + '</ul>')
    open_html.append('  </div>')
    open_html.append('</section>')

    done_html = ['<section id="done">',
                 '  <h2><span class="dot"></span>المهام المنجزة (%d)</h2>' % len(done_todos)]
    for day in sorted(days, reverse=True):
        titles = days[day]
        name = "%s %d %s" % (AR_DAYS[day.weekday()], day.day, AR_MONTHS[day.month])
        items = "".join("<li>%s</li>\n" % html.escape(x) for x in titles).rstrip("\n")
        done_html.append('<details class="day"><summary><span class="dayname">%s</span>'
                         '<span class="count">%d مهمة</span></summary><ul>%s</ul></details>'
                         % (name, len(titles), items))
    done_html.append('  <p class="note">الأيام حسب وقت تسجيل المهمة، والقائمة بتتحدد تلقائيًا مع أي تغيير.</p>')
    done_html.append('</section>')

    page = re.sub(r'<div class="stats">.*?</div>\s*</header>', stats + "\n</header>", base, count=1, flags=re.S)
    page = re.sub(r"<p>كل التعليمات والمواعيد والمهام[^<]*</p>",
                  "<p>كل التعليمات والمواعيد والمهام من أول 23 نوفمبر 2026 · آخر تحديث: %s</p>" % st, page, count=1)
    page = re.sub(r"<footer>[^<]*</footer>",
                  "<footer>اتعملت اللوحة دي خصيصًا ليك · محمية بكلمة سر · آخر تحديث %s</footer>" % st, page, count=1)
    page = re.sub(r'<section id="open">.*?</section>', "\n".join(open_html), page, count=1, flags=re.S)
    page = re.sub(r'<section id="done">.*?</section>', "\n".join(done_html), page, count=1, flags=re.S)

    check_clean(page)
    for path in OUT_PATHS:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(page)
    print("built: %d done, %d open, stamp=%s" % (len(done_todos), len(open_todos), st))


if __name__ == "__main__":
    main()
