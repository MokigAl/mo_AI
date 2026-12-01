from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def test_language_selector_offers_more_than_twenty_languages():
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    block = re.search(r"const languages=\[(.*?)\n \];", source, re.S)
    assert block
    codes = re.findall(r"\['([a-zA-Z-]+)'\s*,", block.group(1))
    codes = [code for code in codes if code != "auto"]
    assert len(codes) > 20
    assert {"ru", "en", "zh-CN", "be"}.issubset(set(codes))


def test_required_interface_locales_have_dedicated_dictionaries():
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    for marker in ("ru:{", "en:{", "'zh-CN':{", "be:{"):
        assert marker in source


def test_registration_and_settings_have_separate_language_selectors():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="registrationLanguage"' in html
    assert 'id="settingInterfaceLanguage"' in html
    assert 'id="settingResponseLanguage"' in html


def test_right_to_left_languages_set_document_direction():
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    assert "document.documentElement.dir=['ar','he'].includes(current)?'rtl':'ltr'" in source


def test_all_supported_locales_have_core_interface_translation_packs():
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    required = (
        "login", "register", "username", "password", "authDescription",
        "language", "newChat", "documents", "emergency", "settings",
        "send", "messagePlaceholder", "languageSettings", "responseLanguage",
        "save", "cancel", "refresh", "subscribe",
    )
    for locale in (
        "es", "fr", "de", "pt", "ja", "ko", "ar", "hi", "tr", "it",
        "pl", "uk", "kk", "uz", "az", "nl", "sv", "da", "fi", "no",
        "cs", "ro", "el", "he", "id", "th", "vi",
    ):
        assert f'"{locale}":[' in source
    for key in required:
        assert f'"{key}"' in source


def test_auto_response_language_is_detected_from_message_not_ui_locale():
    import sys
    sys.path.insert(0, str(ROOT))
    import main

    assert main.resolve_response_language(
        {"interface_language": "en", "response_language": "auto"},
        "Привет, как дела?",
    ) == "ru"
    assert main.resolve_response_language(
        {"interface_language": "ru", "response_language": "auto"},
        "Hello, how are you today?",
    ) == "en"
