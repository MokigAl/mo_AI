from datetime import datetime, timezone

from emergency_monitor import (
    NATIONAL_SOURCE,
    REGION_CATALOG,
    classify_alert,
    get_publication_timestamp,
    get_region_sources,
    is_allowed_official_url,
    is_alert_text,
    parse_publication_time,
    OfficialPageParser,
)


def test_only_verified_government_domains_are_accepted():
    assert is_allowed_official_url("https://mchs.gov.ru/news")
    assert is_allowed_official_url("https://13.mchs.gov.ru/news")
    assert is_allowed_official_url("https://example.gov.ru/news")
    assert not is_allowed_official_url("https://mchs.gov.ru.attacker.example/news")
    assert not is_allowed_official_url("https://mchs-example.com/news")
    assert not is_allowed_official_url("javascript:alert(1)")


def test_missing_publication_time_is_not_invented():
    parser = OfficialPageParser("https://13.mchs.gov.ru/news")
    assert get_publication_timestamp(parser, "Республика Мордовия") is None


def test_explicit_russian_publication_time_uses_region_timezone():
    timestamp = parse_publication_time(
        "2 декабря 2026 г., 10:30",
        "Europe/Moscow",
    )
    expected = int(datetime(2026, 12, 2, 7, 30, tzinfo=timezone.utc).timestamp())
    assert timestamp == expected


def test_official_region_sources_are_from_mchs_domains():
    sources = get_region_sources("Республика Мордовия")
    assert sources[0]["url"] == NATIONAL_SOURCE["url"]
    assert any("13.mchs.gov.ru" in item["url"] for item in sources)
    assert all(is_allowed_official_url(item["url"]) for item in sources)


def test_alert_classification_distinguishes_all_clear():
    assert is_alert_text("Экстренное предупреждение о сильном ветре")
    assert classify_alert("Беспилотная опасность") == "urgent"
    assert classify_alert("Отбой беспилотной опасности") == "ended"
    assert classify_alert("Оперативная сводка о происшествии") == "warning"


def test_region_catalog_is_not_empty_and_has_unique_mchs_hosts():
    assert len(REGION_CATALOG) >= 10
    hosts = [config["host"] for config in REGION_CATALOG.values()]
    assert len(hosts) == len(set(hosts))
    assert all(host.endswith(".mchs.gov.ru") for host in hosts)
