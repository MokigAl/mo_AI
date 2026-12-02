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
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    keys_match = re.search(r"const extendedKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const extendedPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    expected = {
        "es", "fr", "de", "pt", "ja", "ko", "ar", "hi", "tr", "it",
        "pl", "uk", "kk", "uz", "az", "nl", "sv", "da", "fi", "no",
        "cs", "ro", "el", "he", "id", "th", "vi",
    }
    assert set(packs) == expected
    assert len(keys) == 22
    assert len(set(keys)) == len(keys)
    for locale, values in packs.items():
        assert len(values) == len(keys), locale
        assert all(isinstance(value, str) and value.strip() for value in values), locale
        assert len(set(values)) > 1, locale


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
    assert main.resolve_response_language(
        {"interface_language": "en", "response_language": "auto"},
        "Hola, ¿cómo estás hoy?",
    ) == "es"
    assert main.resolve_response_language(
        {"interface_language": "en", "response_language": "auto"},
        "Привіт, як справи?",
    ) == "uk"
    assert main.resolve_response_language(
        {"interface_language": "en", "response_language": "auto"},
        "Добры дзень, як справы?",
    ) == "be"


def test_automatic_language_option_is_refreshed_when_locale_changes():
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    assert "['registrationLanguage','settingInterfaceLanguage','settingResponseLanguage']" in source
    assert "option.textContent=translate('automatic','Automatic')" in source


def test_emergency_navigation_labels_exist_for_all_additional_locales():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    keys_match = re.search(r"const emergencyKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const emergencyPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(keys) == 9
    assert len(packs) == 27
    assert all(len(values) == len(keys) for values in packs.values())
    assert all(all(value.strip() for value in values) for values in packs.values())


def test_account_controls_are_localized_in_all_31_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    keys_match = re.search(r"const accountUiKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const accountUiPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert {"dialogCancel", "dialogConfirm", "addAccount", "switchAccount",
            "changeId", "deleteAccount", "changePassword", "newId", "newUserId"}.issubset(keys)
    assert all(len(values) == len(keys) for values in packs.values())
    assert all(all(isinstance(value, str) and value.strip() for value in values)
               for values in packs.values())


def test_account_management_uses_active_locale_translations():
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    assert "const uiText=(key,fallback)=>window.moAIi18n?.translate(key,fallback)||fallback" in app
    for key in ("dialogCancel", "dialogConfirm", "addAccount", "switchAccount",
                "changeId", "deleteAccount", "currentPassword", "newPassword",
                "changePassword", "selected", "choose"):
        assert f"uiText('{key}'" in app


def test_welcome_screen_copy_is_localized_for_all_31_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    keys_match = re.search(r"const welcomeKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const welcomePacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert {"welcomeEyebrow", "welcomeTitle", "welcomeTitleMark", "welcomeAnna",
            "welcomeMark", "promptIdea", "promptExplain", "promptPlan"}.issubset(keys)
    assert all(len(values) == len(keys) for values in packs.values())
    assert all(all(value.strip() for value in values) for values in packs.values())


def test_welcome_screen_uses_locale_strings_for_both_agents():
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    for key in ("welcomeEyebrow", "welcomeTitle", "welcomeTitleMark",
                "welcomeAnna", "welcomeMark", "promptIdea", "promptExplain", "promptPlan"):
        assert key in app
    assert "uiText(a==='anna'?'welcomeTitle':'welcomeTitleMark'" in app


def test_date_only_formatting_uses_selected_interface_locale():
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    assert "function formatDateOnly(value,options)" in source
    assert "formatDateOnly" in source.split("window.moAIi18n={", 1)[1]
    assert "window.moAIi18n?.formatDateOnly(availableAt*1000)" in app


def test_agent_picker_and_composer_labels_are_localized_for_all_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    keys_match = re.search(r"const agentUiKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const agentUiPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert {"agentSelect", "composerAnna", "composerMark"}.issubset(keys)
    assert all(len(values) == len(keys) for values in packs.values())
    assert "uiText('agentSelect'" in app
    assert "uiText(a==='anna'?'composerAnna':'composerMark'" in app


def test_agent_composer_placeholders_have_all_locale_translations():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    keys_match = re.search(r"const promptPlaceholderKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const promptPlaceholderPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert set(keys) == {"promptPlaceholderAnna", "promptPlaceholderMark"}
    assert all(len(values) == len(keys) for values in packs.values())
    assert "uiText(a==='anna'?'promptPlaceholderAnna':'promptPlaceholderMark'" in app


def test_navigation_dock_is_localized_for_all_supported_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    dock = (ROOT / "static" / "liquid-glass.js").read_text(encoding="utf-8")
    keys_match = re.search(r"const navKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const navPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert set(keys) == {"navLabel", "navChat", "navSettings", "navProfile"}
    assert all(len(values) == len(keys) for values in packs.values())
    assert "moai:locale-changed" in dock
    assert "translate(key,fallback)" in dock


def test_settings_sections_are_localized_in_all_31_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    keys_match = re.search(r"const settingsKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const settingsPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert len(keys) == 42
    assert all(len(values) == len(keys) for values in packs.values())
    for key in keys:
        assert f'data-i18n="{key}"' in html


def test_memory_and_document_library_labels_are_localized_for_all_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    keys_match = re.search(r"const memoryDocsKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const memoryDocsPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert len(keys) == 21
    assert all(len(values) == len(keys) for values in packs.values())
    for key in keys:
        assert f'data-i18n="{key}"' in html or f'data-i18n-placeholder="{key}"' in html


def test_profile_page_labels_are_localized_in_all_31_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    keys_match = re.search(r"const profileKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const profilePacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert all(len(values) == len(keys) for values in packs.values())
    assert all(f'data-i18n="{key}"' in html or f'data-i18n-aria-label="{key}"' in html for key in keys)
    assert "data-i18n-aria-label" in source


def test_onboarding_flow_is_localized_for_all_31_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    app = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    keys_match = re.search(r"const onboardingKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const onboardingPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert len(keys) == 14
    assert all(len(values) == len(keys) for values in packs.values())
    assert "uiText(step[0],step[1])" in app
    assert "uiText(step[2],step[3])" in app
    assert 'data-i18n="onboardingBrand"' in html
    assert 'data-i18n="onboardingSkip"' in html


def test_history_media_and_agent_menu_are_localized_for_all_languages():
    import json

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    keys_match = re.search(r"const navigationContentKeys=(\[.*?\]);", source)
    packs_match = re.search(r"const navigationContentPacks=(\{.*?\});", source)
    assert keys_match and packs_match
    keys = json.loads(keys_match.group(1))
    packs = json.loads(packs_match.group(1))
    assert len(packs) == 31
    assert len(keys) == 16
    assert all(len(values) == len(keys) for values in packs.values())
    for key in keys:
        assert f'data-i18n="{key}"' in html or f'data-i18n-aria-label="{key}"' in html or f'data-i18n-title="{key}"' in html
    assert "data-i18n-title" in source


def test_every_static_i18n_attribute_has_a_catalog_entry():
    import re

    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    keys = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([^"]+)"', html))
    catalog_keys = set(re.findall(r'"([A-Za-z][A-Za-z0-9_]*)"', source))
    assert keys <= catalog_keys, sorted(keys - catalog_keys)


def test_required_locales_translate_all_static_interface_keys():
    import re

    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    keys = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([^"]+)"', html))
    for locale in ("ru", "en", "zh-CN", "be"):
        assert f"'{locale}':{{" in source or f"{locale}:{{" in source
    for key in keys:
        assert key in source, key


def test_all_31_locales_have_complete_settings_memory_and_emergency_catalogs():
    import json
    import re

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    ui_keys = json.loads(re.search(r"const completedUiKeys=(\[.*?\]);", source, re.S).group(1))
    emergency_keys = json.loads(re.search(r"const emergencyCenterKeys=(\[.*?\]);", source, re.S).group(1))
    ui_packs = {}
    for match in re.finditer(r"const completedUiPacks\d*=(\{.*?\});", source, re.S):
        ui_packs.update(json.loads(match.group(1)))
    emergency_packs = {}
    for match in re.finditer(r"const emergencyLocalePacks\d*=(\{.*?\});", source, re.S):
        emergency_packs.update(json.loads(match.group(1)))
    expected = {
        "es", "fr", "de", "pt", "ja", "ko", "ar", "hi", "tr", "it",
        "pl", "uk", "kk", "uz", "az", "nl", "sv", "da", "fi", "no",
        "cs", "ro", "el", "he", "id", "th", "vi",
    }
    assert set(ui_packs) == expected | {"ru", "en", "zh-CN", "be"}
    assert set(emergency_packs) == expected
    for locale in expected:
        assert len(ui_packs[locale]) == len(ui_keys) == 68
        assert len(emergency_packs[locale]) == len(emergency_keys) == 39
        assert all(isinstance(value, str) and value.strip() for value in ui_packs[locale])
        assert all(isinstance(value, str) and value.strip() for value in emergency_packs[locale])


def test_common_server_errors_have_translations_for_all_additional_locales():
    import json
    import re

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    packs = {}
    for match in re.finditer(r"const localizedErrorPacks=(\{.*?\});", source, re.S):
        packs.update(json.loads(match.group(1)))
    assert len(packs) == 27
    assert all(len(values) == 7 for values in packs.values())
    assert all(all(isinstance(value, str) and value.strip() for value in values) for values in packs.values())


def test_all_31_locales_cover_remaining_static_ui_and_accessibility_copy():
    import json
    import re

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    static_keys = json.loads(re.search(r"const staticUiKeys=(\[.*?\]);", source, re.S).group(1))
    extra_keys = json.loads(re.search(r"const extraStaticKeys=(\[.*?\]);", source, re.S).group(1))
    static_packs = {}
    for match in re.finditer(r"const staticUiPacks\d*=(\{.*?\});", source, re.S):
        static_packs.update(json.loads(match.group(1)))
    extra_packs = {}
    for match in re.finditer(r"const extraStaticPacks\d*=(\{.*?\});", source, re.S):
        extra_packs.update(json.loads(match.group(1)))
    expected = {
        "ru", "en", "zh-CN", "be", "es", "fr", "de", "pt", "ja", "ko",
        "ar", "hi", "tr", "it", "pl", "uk", "kk", "uz", "az", "nl",
        "sv", "da", "fi", "no", "cs", "ro", "el", "he", "id", "th", "vi",
    }
    assert set(static_packs) == expected
    assert set(extra_packs) == expected
    assert len(static_keys) == 41
    assert len(extra_keys) == 14
    for locale in expected:
        assert len(static_packs[locale]) == len(static_keys)
        assert len(extra_packs[locale]) == len(extra_keys)
        assert all(isinstance(value, str) and value.strip() for value in static_packs[locale])
        assert all(isinstance(value, str) and value.strip() for value in extra_packs[locale])

    tags = re.findall(r"<[^>]+>", html)
    for tag in tags:
        if re.search(r'placeholder="[^"]*[А-Яа-яЁё]', tag):
            assert "data-i18n-placeholder=" in tag, tag
        if re.search(r'title="[^"]*[А-Яа-яЁё]', tag):
            assert "data-i18n-title=" in tag, tag
        if re.search(r'aria-label="[^"]*[А-Яа-яЁё]', tag):
            assert "data-i18n-aria-label=" in tag, tag


def test_localization_asset_and_service_worker_cache_versions_are_current():
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    worker = (ROOT / "static" / "sw.js").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "/static/i18n.js?v=18" in html
    assert "/static/app.js?v=91" in html
    assert "moai-static-v52" in worker
    assert "moai-static-v52" in workflow


def test_auto_response_language_detects_more_supported_languages():
    import sys
    sys.path.insert(0, str(ROOT))
    import main

    samples = {
        "kk": "Сәлеметсіз бе, бүгін ауа райы қандай? Маған осы мәселе бойынша көмектесе аласыз ба?",
        "tr": "Merhaba, bugün nasılsın? Bu konuda bana yardımcı olabilir misin?",
        "nl": "Hallo, hoe gaat het vandaag? Kun je me hiermee helpen?",
        "id": "Halo, apa kabar hari ini? Bisakah kamu membantu saya dengan pertanyaan ini?",
        "th": "สวัสดี วันนี้คุณเป็นอย่างไรบ้าง คุณช่วยฉันตอบคำถามนี้ได้ไหม",
        "vi": "Xin chào, hôm nay bạn khỏe không? Bạn có thể giúp tôi trả lời câu hỏi này không?",
        "uz": "Assalomu alaykum, bugun ob-havo qanday? Iltimos, yordam bera olasizmi?",
        "az": "Salam, bu gün hava necədir? Mənə kömək edə bilərsinizmi?",
        "kk": "Сәлеметсіз бе, бүгін ауа райы қандай? Маған осы мәселе бойынша көмектесе аласыз ба?",
    }
    for expected, message in samples.items():
        assert main.resolve_response_language(
            {"interface_language": "ru", "response_language": "auto"},
            message,
        ) == expected


def test_runtime_messages_are_localized_in_all_31_languages():
    import json
    import re

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    keys = json.loads(re.search(r"const runtimeUiKeys=(\[.*?\]);", source, re.S).group(1))
    packs = {}
    for match in re.finditer(r"const runtimeUiPacks\d*=(\{.*?\});", source, re.S):
        packs.update(json.loads(match.group(1)))
    labels = json.loads(re.search(r"const copyResponseLabels=(\{.*?\});", source, re.S).group(1))
    expected = {
        "ru", "en", "zh-CN", "be", "es", "fr", "de", "pt", "ja", "ko",
        "ar", "hi", "tr", "it", "pl", "uk", "kk", "uz", "az", "nl",
        "sv", "da", "fi", "no", "cs", "ro", "el", "he", "id", "th", "vi",
    }
    assert len(keys) == 31
    assert set(packs) == expected
    assert set(labels) == expected
    for locale in expected:
        assert len(packs[locale]) == len(keys)
        assert all(isinstance(value, str) and value.strip() for value in packs[locale])
        assert labels[locale].strip()


def test_unmapped_backend_errors_fall_back_to_the_selected_locale():
    import json
    import re

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    labels = json.loads(re.search(r"const genericErrorLabels=(\{.*?\});", source, re.S).group(1))
    assert len(labels) == 31
    assert all(isinstance(value, str) and value.strip() for value in labels.values())
    assert "genericErrorLabels[current]" in source


def test_location_enabled_status_has_all_supported_locales():
    import json
    import re

    source = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    labels = json.loads(re.search(r"const locationOnLabels=(\{.*?\});", source, re.S).group(1))
    assert len(labels) == 31
    assert all(isinstance(value, str) and value.strip() for value in labels.values())
