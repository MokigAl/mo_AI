import main


def test_emergency_request_detection_covers_user_examples():
    assert main.is_emergency_request("Почему сирена в Москве?")
    assert main.is_emergency_request("Что происходит в моём регионе?")
    assert main.is_emergency_request("Что происходит в моем регионе?")
    assert main.is_emergency_request("Есть ли сейчас тревога?")
    assert not main.is_emergency_request("Какая погода в Москве?")


def test_emergency_location_parser_extracts_explicit_city_case_insensitively():
    assert main.extract_explicit_emergency_location("Почему сирена в Москве?") == "Москве"
    assert main.extract_explicit_emergency_location("Есть ли тревога в казани сейчас?") == "казани"
    assert main.extract_explicit_emergency_location("Что происходит в моём регионе?") == ""


def test_emergency_search_query_prioritizes_official_domains_and_current_date():
    query = main.build_emergency_search_query("Есть ли тревога?", "Саранск, Республика Мордовия", "01.12.2026 18:00 UTC")
    assert "Саранск, Республика Мордовия" in query
    assert "site:mchs.gov.ru" in query
    assert "site:gov.ru" in query
    assert "01.12.2026 18:00 UTC" in query


def test_only_official_emergency_domains_are_allowed():
    assert main.is_official_emergency_source("https://mchs.gov.ru/news")
    assert main.is_official_emergency_source("https://13.mchs.gov.ru/news")
    assert main.is_official_emergency_source("https://gov.ru/news")
    assert main.is_official_emergency_source("https://www.mos.ru/news/")
    assert not main.is_official_emergency_source("https://example.com/mchs")
    assert not main.is_official_emergency_source("https://fake-mchs.gov.ru.example.com/")


def test_emergency_assistance_setting_is_enabled_by_default():
    assert main.DEFAULT_PERSONALIZATION["emergency_assistance_enabled"] is True
    assert "emergency_assistance_enabled" in main.PersonalizationUpdate.model_fields
    assert "112" in main.EMERGENCY_RESPONSE_DISCLAIMER
    assert "МЧС России" in main.EMERGENCY_RESPONSE_DISCLAIMER


def test_official_region_registry_has_mordovia_and_national_channel():
    from emergency_monitor import REGION_CATALOG, get_region_sources
    region = REGION_CATALOG["Республика Мордовия"]
    assert len(REGION_CATALOG) >= 85
    assert region["host"] == "13.mchs.gov.ru"
    assert region["channel"] == "https://max.ru/id1326192116_gos"
    sources = get_region_sources("Республика Мордовия")
    assert sources[0]["region"] == "Россия"
    assert sources[0]["rss_url"].endswith("/vse-novosti/rss")
    assert sources[1]["url"] == "https://13.mchs.gov.ru/deyatelnost/stranicy-s-glavnoy/operativnaya-informaciya/shtormovye-i-ekstrennye-preduprezhdeniya"
    assert sources[1]["rss_url"].endswith("/shtormovye-i-ekstrennye-preduprezhdeniya/rss")
    assert sources[2]["url"].endswith("/operativnye-sobytiya")


def test_alert_classification_distinguishes_warning_urgent_and_all_clear():
    from emergency_monitor import classify_alert, is_alert_text
    assert is_alert_text("Экстренное предупреждение о сильном ветре")
    assert classify_alert("Объявлена ракетная опасность") == "urgent"
    assert classify_alert("Экстренное предупреждение о сильном ветре") == "warning"
    assert classify_alert("Пожар в жилом доме") == "info"
    assert classify_alert("Отбой ракетной опасности") == "ended"


def test_publication_time_requires_an_explicit_timezone():
    from emergency_monitor import parse_publication_time
    assert parse_publication_time("2026-12-01T16:06:00+03:00") is not None
    assert parse_publication_time("2026-12-01T16:06:00") is None
    assert parse_publication_time("not a date") is None
    assert parse_publication_time("16 октября 2026, 06:00", "Республика Мордовия") is not None
    assert parse_publication_time("16.10.2026 06:00", "Республика Мордовия") is not None


def test_official_page_parser_extracts_timestamp_and_coordinates():
    from emergency_monitor import OfficialPageParser, get_publication_timestamp
    parser = OfficialPageParser("https://13.mchs.gov.ru/news")
    parser.feed('<meta property="article:published_time" content="2026-12-01T16:06:00+03:00"><meta name="geo.position" content="54.18;45.18"><a href="/news/1">Экстренное предупреждение</a>')
    assert parser.links[0]["title"] == "Экстренное предупреждение"
    assert get_publication_timestamp(parser) is not None
    assert parser.latitude == 54.18 and parser.longitude == 45.18


def test_language_detection_handles_required_languages():
    assert main.detect_message_language("Привет, как дела?") == "ru"
    assert main.detect_message_language("Што ты робіш сёння?") == "be"
    assert main.detect_message_language("你好，最近怎么样？") == "zh-CN"
    assert main.detect_message_language("Привіт, як ти?") == "uk"
    assert main.detect_message_language("Hello, how are you doing today?") == "en"


def test_audio_chat_payload_and_registration_locale_are_available():
    assert "audio_data" in main.ChatInput.model_fields
    assert "audio_mime" in main.ChatInput.model_fields
    assert "interface_language" in main.Registration.model_fields
    assert "response_language" in main.PersonalizationUpdate.model_fields


def test_official_rss_parser_extracts_alert_time_and_coordinates():
    from emergency_monitor import parse_rss_feed
    feed = """<?xml version="1.0"?>
    <rss version="2.0" xmlns:geo="http://www.w3.org/2003/01/geo/wgs84_pos#">
      <channel><item>
        <title>Экстренное предупреждение о сильном ветре</title>
        <link>https://13.mchs.gov.ru/news/123</link>
        <pubDate>Tue, 01 Dec 2026 10:00:00 +0300</pubDate>
        <description><![CDATA[Порывы ветра могут достигать опасных значений.]]></description>
        <geo:lat>54.18</geo:lat><geo:long>45.18</geo:long>
      </item><item>
        <title>Сборная МЧС выиграла соревнования</title>
        <link>https://13.mchs.gov.ru/news/124</link>
        <pubDate>Tue, 01 Dec 2026 11:00:00 +0300</pubDate>
      </item></channel>
    </rss>"""
    items = parse_rss_feed(feed, "https://13.mchs.gov.ru/feed/rss", "Республика Мордовия")
    assert len(items) == 1
    assert items[0]["title"].startswith("Экстренное предупреждение")
    assert items[0]["latitude"] == 54.18
    assert items[0]["longitude"] == 45.18
    assert items[0]["published_at"] > 0


def test_official_source_validator_requires_https_and_mchs_domain():
    from emergency_monitor import is_allowed_official_url
    assert is_allowed_official_url("https://13.mchs.gov.ru/news")
    assert not is_allowed_official_url("http://13.mchs.gov.ru/news")
    assert not is_allowed_official_url("https://mchs.gov.ru.example.com/news")


def test_push_requires_explicit_valid_vapid_contact(monkeypatch):
    monkeypatch.setattr(main, "webpush", lambda **kwargs: None)
    monkeypatch.setattr(main, "VAPID_PUBLIC_KEY", "public-key")
    monkeypatch.setattr(main, "VAPID_PRIVATE_KEY", "private-key")
    monkeypatch.setattr(main, "VAPID_SUBJECT", "")
    assert not main.emergency_vapid_ready()
    monkeypatch.setattr(main, "VAPID_SUBJECT", "http://example.com/contact")
    assert not main.emergency_vapid_ready()
    monkeypatch.setattr(main, "VAPID_SUBJECT", "https://")
    assert not main.emergency_vapid_ready()
    monkeypatch.setattr(main, "VAPID_SUBJECT", "mailto:not-an-email")
    assert not main.emergency_vapid_ready()
    monkeypatch.setattr(main, "VAPID_SUBJECT", "mailto:admin@example.com")
    assert main.emergency_vapid_ready()
    monkeypatch.setattr(main, "VAPID_SUBJECT", "https://moai.example/contact")
    assert main.emergency_vapid_ready()
