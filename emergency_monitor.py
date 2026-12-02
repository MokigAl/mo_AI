"""Official-source emergency bulletin discovery helpers for moAI.

Only public pages under verified government/MChS domains are configured here.
Missing publication timestamps or coordinates remain missing; never synthesize them.
"""
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit

REGION_CATALOG = {
    "г. Москва": {"host": "moscow.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Белгородская область": {"host": "31.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Брянская область": {"host": "32.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Владимирская область": {"host": "33.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Воронежская область": {"host": "36.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ивановская область": {"host": "37.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Калужская область": {"host": "40.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Костромская область": {"host": "44.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Курская область": {"host": "46.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Липецкая область": {"host": "48.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Московская область": {"host": "50.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Орловская область": {"host": "57.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Рязанская область": {"host": "62.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Смоленская область": {"host": "67.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Тамбовская область": {"host": "68.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Тверская область": {"host": "69.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Тульская область": {"host": "71.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ярославская область": {"host": "76.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Башкортостан": {"host": "02.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Марий Эл": {"host": "12.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Мордовия": {"host": "13.mchs.gov.ru", "news_path": "/deyatelnost/stranicy-s-glavnoy/operativnaya-informaciya/shtormovye-i-ekstrennye-preduprezhdeniya", "extra_paths": ["/deyatelnost/stranicy-s-glavnoy/operativnaya-informaciya/operativnye-sobytiya"], "channel": "https://max.ru/id1326192116_gos", "channel_name": "МЧС Мордовии"},
    "Республика Татарстан": {"host": "16.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "https://max.ru/mchs_tatarstan", "channel_name": "ГУ МЧС России по Республике Татарстан"},
    "Удмуртская Республика": {"host": "18.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Чувашская Республика": {"host": "21.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Кировская область": {"host": "43.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Нижегородская область": {"host": "52.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Оренбургская область": {"host": "56.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Пензенская область": {"host": "58.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Пермский край": {"host": "59.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Самарская область": {"host": "63.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Саратовская область": {"host": "64.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ульяновская область": {"host": "73.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Карелия": {"host": "10.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Коми": {"host": "11.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Архангельская область": {"host": "29.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Вологодская область": {"host": "35.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Калининградская область": {"host": "39.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ленинградская область": {"host": "47.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Мурманская область": {"host": "51.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Новгородская область": {"host": "53.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Псковская область": {"host": "60.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "г. Санкт-Петербург": {"host": "78.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ненецкий автономный округ": {"host": "83.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Адыгея": {"host": "01.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Калмыкия": {"host": "08.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Краснодарский край": {"host": "23.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Астраханская область": {"host": "30.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Волгоградская область": {"host": "34.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ростовская область": {"host": "61.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Крым": {"host": "82.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "г. Севастополь": {"host": "92.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Донецкая Народная Республика": {"host": "80.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Луганская Народная Республика": {"host": "81.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Запорожская область": {"host": "85.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Херсонская область": {"host": "84.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Дагестан": {"host": "05.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Ингушетия": {"host": "06.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Кабардино-Балкарская Республика": {"host": "07.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Карачаево-Черкесская Республика": {"host": "09.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Северная Осетия — Алания": {"host": "15.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ставропольский край": {"host": "26.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Чеченская Республика": {"host": "95.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Курганская область": {"host": "45.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Свердловская область": {"host": "66.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Тюменская область": {"host": "72.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Челябинская область": {"host": "74.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ямало-Ненецкий автономный округ": {"host": "89.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Ханты-Мансийский автономный округ — Югра": {"host": "86.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Алтай": {"host": "04.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Тыва": {"host": "17.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Хакасия": {"host": "19.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Алтайский край": {"host": "22.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Красноярский край": {"host": "24.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Иркутская область": {"host": "38.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Кемеровская область — Кузбасс": {"host": "42.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Новосибирская область": {"host": "54.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Омская область": {"host": "55.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Томская область": {"host": "70.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Бурятия": {"host": "03.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Республика Саха (Якутия)": {"host": "14.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Приморский край": {"host": "25.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Хабаровский край": {"host": "27.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Амурская область": {"host": "28.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Камчатский край": {"host": "41.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Магаданская область": {"host": "49.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Сахалинская область": {"host": "65.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Забайкальский край": {"host": "75.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Еврейская автономная область": {"host": "79.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
    "Чукотский автономный округ": {"host": "87.mchs.gov.ru", "news_path": "/deyatelnost/press-centr/vse_novosti", "extra_paths": [], "channel": "", "channel_name": ""},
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
    "г. Москва": "Europe/Moscow",
    "Белгородская область": "Europe/Moscow",
    "Брянская область": "Europe/Moscow",
    "Владимирская область": "Europe/Moscow",
    "Воронежская область": "Europe/Moscow",
    "Ивановская область": "Europe/Moscow",
    "Калужская область": "Europe/Moscow",
    "Костромская область": "Europe/Moscow",
    "Курская область": "Europe/Moscow",
    "Липецкая область": "Europe/Moscow",
    "Московская область": "Europe/Moscow",
    "Орловская область": "Europe/Moscow",
    "Рязанская область": "Europe/Moscow",
    "Смоленская область": "Europe/Moscow",
    "Тамбовская область": "Europe/Moscow",
    "Тверская область": "Europe/Moscow",
    "Тульская область": "Europe/Moscow",
    "Ярославская область": "Europe/Moscow",
    "Республика Башкортостан": "Asia/Yekaterinburg",
    "Республика Марий Эл": "Europe/Moscow",
    "Республика Мордовия": "Europe/Moscow",
    "Республика Татарстан": "Europe/Moscow",
    "Удмуртская Республика": "Europe/Samara",
    "Чувашская Республика": "Europe/Moscow",
    "Кировская область": "Europe/Kirov",
    "Нижегородская область": "Europe/Moscow",
    "Оренбургская область": "Asia/Yekaterinburg",
    "Пензенская область": "Europe/Moscow",
    "Пермский край": "Asia/Yekaterinburg",
    "Самарская область": "Europe/Samara",
    "Саратовская область": "Europe/Saratov",
    "Ульяновская область": "Europe/Samara",
    "Республика Карелия": "Europe/Moscow",
    "Республика Коми": "Europe/Moscow",
    "Архангельская область": "Europe/Moscow",
    "Вологодская область": "Europe/Moscow",
    "Калининградская область": "Europe/Kaliningrad",
    "Ленинградская область": "Europe/Moscow",
    "Мурманская область": "Europe/Moscow",
    "Новгородская область": "Europe/Moscow",
    "Псковская область": "Europe/Moscow",
    "г. Санкт-Петербург": "Europe/Moscow",
    "Ненецкий автономный округ": "Europe/Moscow",
    "Республика Адыгея": "Europe/Moscow",
    "Республика Калмыкия": "Europe/Moscow",
    "Краснодарский край": "Europe/Moscow",
    "Астраханская область": "Europe/Moscow",
    "Волгоградская область": "Europe/Moscow",
    "Ростовская область": "Europe/Moscow",
    "Республика Крым": "Europe/Moscow",
    "г. Севастополь": "Europe/Moscow",
    "Донецкая Народная Республика": "Europe/Moscow",
    "Луганская Народная Республика": "Europe/Moscow",
    "Запорожская область": "Europe/Moscow",
    "Херсонская область": "Europe/Moscow",
    "Республика Дагестан": "Europe/Moscow",
    "Республика Ингушетия": "Europe/Moscow",
    "Кабардино-Балкарская Республика": "Europe/Moscow",
    "Карачаево-Черкесская Республика": "Europe/Moscow",
    "Республика Северная Осетия — Алания": "Europe/Moscow",
    "Ставропольский край": "Europe/Moscow",
    "Чеченская Республика": "Europe/Moscow",
    "Курганская область": "Asia/Yekaterinburg",
    "Свердловская область": "Asia/Yekaterinburg",
    "Тюменская область": "Asia/Yekaterinburg",
    "Челябинская область": "Asia/Yekaterinburg",
    "Ямало-Ненецкий автономный округ": "Asia/Yekaterinburg",
    "Ханты-Мансийский автономный округ — Югра": "Asia/Yekaterinburg",
    "Республика Алтай": "Asia/Barnaul",
    "Республика Тыва": "Asia/Krasnoyarsk",
    "Республика Хакасия": "Asia/Krasnoyarsk",
    "Алтайский край": "Asia/Barnaul",
    "Красноярский край": "Asia/Krasnoyarsk",
    "Иркутская область": "Asia/Irkutsk",
    "Кемеровская область — Кузбасс": "Asia/Novokuznetsk",
    "Новосибирская область": "Asia/Novosibirsk",
    "Омская область": "Asia/Omsk",
    "Томская область": "Asia/Tomsk",
    "Республика Бурятия": "Asia/Irkutsk",
    "Республика Саха (Якутия)": "Asia/Yakutsk",
    "Приморский край": "Asia/Vladivostok",
    "Хабаровский край": "Asia/Vladivostok",
    "Амурская область": "Asia/Yakutsk",
    "Камчатский край": "Asia/Kamchatka",
    "Магаданская область": "Asia/Magadan",
    "Сахалинская область": "Asia/Sakhalin",
    "Забайкальский край": "Asia/Chita",
    "Еврейская автономная область": "Asia/Vladivostok",
    "Чукотский автономный округ": "Asia/Anadyr",
}
TIMEZONE_FALLBACK_OFFSETS = {
    "Europe/Moscow": 3, "Europe/Samara": 4, "Europe/Saratov": 4, "Europe/Kirov": 3,
    "Europe/Kaliningrad": 2, "Asia/Yekaterinburg": 5, "Asia/Barnaul": 7,
    "Asia/Krasnoyarsk": 7, "Asia/Novokuznetsk": 7, "Asia/Novosibirsk": 7,
    "Asia/Omsk": 6, "Asia/Tomsk": 7, "Asia/Irkutsk": 8, "Asia/Yakutsk": 9,
    "Asia/Vladivostok": 10, "Asia/Kamchatka": 12, "Asia/Magadan": 11,
    "Asia/Sakhalin": 11, "Asia/Chita": 9, "Asia/Anadyr": 12,
}


def source_timezone(timezone_name):
    try:
        return ZoneInfo(timezone_name)
    except (KeyError, ValueError):
        return timezone(timedelta(hours=TIMEZONE_FALLBACK_OFFSETS.get(timezone_name, 3)))


RUSSIAN_MONTHS = {
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6,
    "июля": 7, "августа": 8, "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
}


def parse_publication_time(value, timezone_name=None):
    """Parse ISO timestamps, or an explicit local Russian date/time with a known source timezone."""
    timezone_name = REGION_TIMEZONES.get(str(timezone_name or ""), timezone_name)
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            if not timezone_name:
                return None
            parsed = parsed.replace(tzinfo=source_timezone(timezone_name))
        return int(parsed.astimezone(timezone.utc).timestamp())
    except (TypeError, ValueError, OverflowError, KeyError):
        pass
    if not timezone_name:
        return None
    # Accept both IANA time-zone IDs and human-readable region labels.
    timezone_name = REGION_TIMEZONES.get(str(timezone_name).strip(), timezone_name)
    match = re.search(r"(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+(\d{4})(?:\s*г\.?)?[, ]+?(\d{1,2}):(\d{2})", raw, re.I)
    if not match:
        match = re.search(r"(\d{1,2})[.]([0-9]{1,2})[.](\d{4})\s+(\d{1,2}):(\d{2})", raw)
        if not match:
            return None
        day, month, year, hour, minute = map(int, match.groups())
    else:
        day, month, year, hour, minute = int(match.group(1)), RUSSIAN_MONTHS[match.group(2).lower()], int(match.group(3)), int(match.group(4)), int(match.group(5))
    try:
        parsed = datetime(year, month, day, hour, minute, tzinfo=source_timezone(timezone_name))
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
    sources = [{"name": NATIONAL_SOURCE["name"], "url": NATIONAL_SOURCE["url"], "rss_url": NATIONAL_SOURCE["rss_url"], "channel": NATIONAL_SOURCE["channel"], "channel_name": NATIONAL_SOURCE["channel_name"], "region": "Россия"}]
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
                    parsed = parsed.replace(tzinfo=source_timezone(REGION_TIMEZONES.get(region, "Europe/Moscow")))
                published_at = int(parsed.astimezone(timezone.utc).timestamp())
            except (TypeError, ValueError, OverflowError, KeyError):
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
