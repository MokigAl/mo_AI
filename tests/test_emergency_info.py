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
