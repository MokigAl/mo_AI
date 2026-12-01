"""Official-source emergency bulletin discovery helpers for moAI.

Only public pages under verified government/MChS domains are configured here.
Missing publication timestamps or coordinates remain missing; never synthesize them.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit

REGION_CATALOG = {
    "Республика Мордовия": {"code": "13", "host": "13.mchs.gov.ru", "news_path": "/deyatelnost/stranicy-s-glavnoy/operativnaya-informaciya/shtormovye-i-ekstrennye-preduprezhdeniya", "extra_paths": ["/deyatelnost/stranicy-s-glavnoy/operativnaya-informaciya/operativnye-sobytiya"], "channel": "https://max.ru/id1326192116_gos", "channel_name": "МЧС Мордовии"},
    "Республика Татарстан": {"code": "16", "host": "16.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "https://max.ru/mchs_tatarstan", "channel_name": "ГУ МЧС России по Республике Татарстан"},
    "Республика Башкортостан": {"code": "02", "host": "02.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Удмуртская Республика": {"code": "18", "host": "18.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Чувашская Республика": {"code": "21", "host": "21.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Республика Марий Эл": {"code": "12", "host": "12.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Кировская область": {"code": "43", "host": "43.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Нижегородская область": {"code": "52", "host": "52.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Оренбургская область": {"code": "56", "host": "56.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Пензенская область": {"code": "58", "host": "58.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Пермский край": {"code": "59", "host": "59.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Самарская область": {"code": "63", "host": "63.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Саратовская область": {"code": "64", "host": "64.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
    "Ульяновская область": {"code": "73", "host": "73.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "channel": "", "channel_name": ""},
}
NATIONAL_SOURCE = {
    "name": "МЧС России",
    "url": "https://mchs.gov.ru/deyatelnost/press-centr/vse-novosti",
    "rss_url": "https://mchs.gov.ru/deyatelnost/press-centr/vse-novosti/rss",
    "channel": "https://max.ru/mchs_official",
    "channel_name": "МЧС России",
}
ALERT_RE = re.compile(
    r"экстренн.{0,20}предупрежден|штормов.{0,15}предупрежден|"
    r"беспилотн.{0,20}опасност|ракетн.{0,20}опасност|воздушн.{0,20}тревог|"
    r"сигнал.{0,30}опасност|угроз.{0,30}(?:жизни|населени|атаки)|"
    r"эвакуац|чрезвыча[йи]н.{0,20}ситуац|опасн.{0,20}(?:погод|явлени)|"
    r"подтоплен|павод|ураган|смерч|сильн.{0,20}ветер|заморозк|"
    r"закрыт.{0,30}(?:дорог|трасс)|режим.{0,20}чс|отбой|отмен[её]н|снят.{0,15}(?:режим|сигнал)|"
    r"оперативн.{0,20}событи|на контроле.{0,30}мчс|сводк.{0,20}чс|"
    r"происшестви|пожар|дтп|авари|обрушен|взрыв|пострадал|погиб",
    re.IGNORECASE,
)
ENDED_RE = re.compile(r"отбой|отмен[её]н|снят.{0,15}(?:режим|ограничени|сигнал)|угроз.{0,15}миновал", re.IGNORECASE)


def is_alert_text(value):
    return bool(ALERT_RE.search(str(value or "")))


def classify_alert(value):
    text = str(value or "")
    if ENDED_RE.search(text):
        return "ended"
    if re.search(r"беспилотн.{0,20}опасност|ракетн.{0,20}опасност|воздушн.{0,20}тревог|эвакуац|сигнал.{0,30}опасност|угроз.{0,30}(?:жизни|населени|атаки)", text, re.I):
        return "urgent"
    if re.search(r"экстренн.{0,20}предупрежден|штормов.{0,15}предупрежден|опасн.{0,20}(?:погод|явлени)|подтоплен|павод|ураган|смерч|сильн.{0,20}ветер|заморозк|закрыт.{0,30}(?:дорог|трасс)|режим.{0,20}чс|чрезвыча[йи]н.{0,20}ситуац", text, re.I):
        return "warning"
    return "info"


REGION_TIMEZONES = {
    "Россия": "Europe/Moscow",
    "Республика Мордовия": "Europe/Moscow",
    "Республика Татарстан": "Europe/Moscow",
    "Республика Башкортостан": "Asia/Yekaterinburg",
    "Удмуртская Республика": "Europe/Samara",
    "Чувашская Республика": "Europe/Moscow",
    "Республика Марий Эл": "Europe/Moscow",
    "Кировская область": "Europe/Kirov",
    "Нижегородская область": "Europe/Moscow",
    "Оренбургская область": "Asia/Yekaterinburg",
    "Пензенская область": "Europe/Moscow",
    "Пермский край": "Asia/Yekaterinburg",
    "Самарская область": "Europe/Samara",
    "Саратовская область": "Europe/Saratov",
    "Ульяновская область": "Europe/Samara",
}
RUSSIAN_MONTHS = {
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6,
    "июля": 7, "августа": 8, "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
}


def parse_publication_time(value, timezone_name=None):
    """Parse ISO timestamps, or an explicit local Russian date/time with a known source timezone."""
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            if not timezone_name:
                return None
            parsed = parsed.replace(tzinfo=ZoneInfo(timezone_name))
        return int(parsed.astimezone(timezone.utc).timestamp())
    except (TypeError, ValueError, OverflowError):
        pass
    if not timezone_name:
        return None
    match = re.search(r"(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+(\d{4})(?:\s*г\.?)?[, ]+?(\d{1,2}):(\d{2})", raw, re.I)
    if not match:
        match = re.search(r"(\d{1,2})[.]([0-9]{1,2})[.](\d{4})\s+(\d{1,2}):(\d{2})", raw)
        if not match:
            return None
        day, month, year, hour, minute = map(int, match.groups())
    else:
        day, month, year, hour, minute = int(match.group(1)), RUSSIAN_MONTHS[match.group(2).lower()], int(match.group(3)), int(match.group(4)), int(match.group(5))
    try:
        parsed = datetime(year, month, day, hour, minute, tzinfo=ZoneInfo(timezone_name))
        return int(parsed.astimezone(timezone.utc).timestamp())
    except (TypeError, ValueError, OverflowError, KeyError):
        return None


class OfficialPageParser(HTMLParser):
    def __init__(self, base_url=""):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links = []
        self._anchor = None
        self.published_values = []
        self.latitude = None
        self.longitude = None
        self._time_open = False
        self._time_value = ""
        self._script_geo = False
        self.geo_json = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "a" and attrs.get("href"):
            self._anchor = {"url": urljoin(self.base_url, attrs["href"]), "title": ""}
        if tag.lower() == "time":
            self._time_open = True
            if attrs.get("datetime"):
                self.published_values.append(attrs["datetime"])
        if tag.lower() == "meta":
            key = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
            content = attrs.get("content", "")
            if key in {"article:published_time", "datepublished", "date"} and content:
                self.published_values.append(content)
            if key in {"geo.position", "icbm"} and content:
                parts = re.split(r"[,;\s]+", content.strip())
                if len(parts) >= 2:
                    try:
                        self.latitude, self.longitude = float(parts[0]), float(parts[1])
                    except ValueError:
                        pass
        if tag.lower() == "script" and "geo+json" in (attrs.get("type") or "").lower():
            self._script_geo = True

    def handle_data(self, data):
        if self._anchor is not None:
            self._anchor["title"] += data
        if self._time_open:
            value = data.strip()
            if value:
                self.published_values.append(value)
        if self._script_geo and data.strip():
            try:
                self.geo_json = data.strip()[:200000]
            except Exception:
                self.geo_json = None

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._anchor is not None:
            item = {"url": self._anchor["url"], "title": re.sub(r"\s+", " ", self._anchor["title"]).strip()}
            if item["title"]:
                self.links.append(item)
            self._anchor = None
        if tag.lower() == "time":
            self._time_open = False
        if tag.lower() == "script":
            self._script_geo = False


def is_allowed_official_url(url):
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    return host == "mchs.gov.ru" or host.endswith(".mchs.gov.ru") or host == "gov.ru" or host.endswith(".gov.ru")


def get_region_sources(region):
    sources = [{"name": NATIONAL_SOURCE["name"], "url": NATIONAL_SOURCE["url"], "channel": NATIONAL_SOURCE["channel"], "channel_name": NATIONAL_SOURCE["channel_name"], "region": "Россия"}]
    config = REGION_CATALOG.get(region)
    if config:
        paths = [config.get("news_path", "/deyatelnost/press-centr/vse_novosti"), *config.get("extra_paths", [])]
        for index, path in enumerate(paths):
            sources.append({
                "name": config["channel_name"] or ("МЧС · " + region),
                "url": f"https://{config['host']}{path}",
                "rss_url": f"https://{config['host']}{path.rstrip('/')}/rss",
                "channel": config["channel"] if index == 0 else "",
                "channel_name": config["channel_name"] if index == 0 else "",
                "region": region,
            })
    return sources



def parse_rss_feed(xml_text, source_url, region=""):
    """Parse RSS/Atom entries from a configured official MChS feed."""
    try:
        root = ET.fromstring(str(xml_text or "")[:2_000_000])
    except (ET.ParseError, DefusedXmlException):
        return None

    def child_text(node, names):
        for child in list(node):
            local = child.tag.rsplit("}", 1)[-1].lower()
            if local in names:
                if local == "link" and child.attrib.get("href"):
                    return child.attrib["href"]
                return "".join(child.itertext()).strip()
        return ""

    items = []
    for node in root.iter():
        local = node.tag.rsplit("}", 1)[-1].lower()
        if local not in {"item", "entry"}:
            continue
        title = child_text(node, {"title"})
        link = child_text(node, {"link"})
        if not link:
            continue
        link = urljoin(source_url, link)
        if not is_allowed_official_url(link):
            continue
        description = child_text(node, {"description", "summary", "encoded", "content"})
        plain_summary = re.sub(r"<[^>]+>", " ", description)
        plain_summary = re.sub(r"\s+", " ", plain_summary).strip()[:1000]
        if not is_alert_text(title + " " + plain_summary):
            continue
        date_value = child_text(node, {"pubdate", "published", "updated", "date"})
        published_at = None
        if date_value:
            try:
                parsed = parsedate_to_datetime(date_value)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=ZoneInfo(REGION_TIMEZONES.get(region, "Europe/Moscow")))
                published_at = int(parsed.astimezone(timezone.utc).timestamp())
            except (TypeError, ValueError, OverflowError):
                published_at = parse_publication_time(date_value, REGION_TIMEZONES.get(region, "Europe/Moscow"))
        if published_at is None:
            continue
        lat = lon = None
        for child in node.iter():
            child_name = child.tag.rsplit("}", 1)[-1].lower()
            try:
                if child_name in {"lat", "latitude"}:
                    lat = float((child.text or "").strip())
                elif child_name in {"long", "lon", "longitude"}:
                    lon = float((child.text or "").strip())
            except (TypeError, ValueError):
                lat = lon = None
        if lat is not None and lon is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
            lat = lon = None
        items.append({
            "title": re.sub(r"\s+", " ", title).strip()[:300],
            "url": link,
            "published_at": published_at,
            "summary": plain_summary,
            "latitude": lat,
            "longitude": lon,
        })
    return items


def get_publication_timestamp(parser, region=""):
    timezone_name = REGION_TIMEZONES.get(region, "Europe/Moscow")
    for value in parser.published_values:
        timestamp = parse_publication_time(value, timezone_name)
        if timestamp is not None:
            return timestamp
    return None
