from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from app.naming import (
    DOMAIN_STYLE_PRESETS,
    NamingRule,
    NamingSettings,
    PageVariable,
    SourcePage,
    Style,
    buildName,
    isXPath,
    matchHost,
    toStyledText,
    unknownTokens,
)

TODAY = date(2026, 12, 14)
SONG = "Never Gonna Give You Up.mp4"
CHANNEL_XPATH = "//ytd-video-owner-renderer//*[@id='channel-name']//a/text()"
USERNAME = PageVariable("username", CHANNEL_XPATH, Style(case="kebab", prefix="#"))
YOUTUBE_RULE = NamingRule("YouTube", ("*.youtube.com", "youtube.in"), "{username} {name} {domain}", (USERNAME,))
DEFAULT_RULE_ONLY = NamingSettings(isEnabled=True)
WITH_YOUTUBE_RULE = NamingSettings(isEnabled=True, rules=(YOUTUBE_RULE,))
HOST_MATCH_CASES = json.loads((Path(__file__).parent / "samples" / "host_match.json").read_text("utf-8"))


def build(name=SONG, host="www.youtube.com", variables=None, settings=DEFAULT_RULE_ONLY, isFolder=False) -> str:
    return buildName(name, isFolder, SourcePage(host, variables or {}), settings, TODAY)


@pytest.mark.parametrize(("name", "host"), [
    (SONG, "www.youtube.com"),
    ("report.pdf", "www.example.org"),
    ("ubuntu-24.04.iso", ""),
])
def test_build_name_while_disabled_keeps_name(name, host):
    assert build(name, host, {"username": "Rick Astley"}, NamingSettings(rules=(YOUTUBE_RULE,))) == name


@pytest.mark.parametrize(("host", "expected"), [
    ("www.youtube.com", "Never Gonna Give You Up #youtube.mp4"),
    ("youtube.in", "Never Gonna Give You Up #youtube.in.mp4"),
    ("m.youtube.com", "Never Gonna Give You Up #youtube.mp4"),
    ("music.youtube.com", "Never Gonna Give You Up #music.youtube.mp4"),
    ("www.bbc.co.uk", "Never Gonna Give You Up #bbc.co.uk.mp4"),
    ("xn--bcher-kva.de", "Never Gonna Give You Up #bücher.de.mp4"),
    ("192.168.1.20", SONG),
    ("localhost", SONG),
    ("", SONG),
])
def test_build_name_with_default_rule_appends_domain_tag(host, expected):
    assert build(host=host) == expected


def test_build_name_with_brackets_style_capitalizes_domain():
    settings = NamingSettings(isEnabled=True, domainStyle=DOMAIN_STYLE_PRESETS[1])
    assert build("report.pdf", "www.example.org", settings=settings) == "report [Example.org].pdf"


def test_build_name_with_page_variable_writes_channel_before_name():
    name = build(variables={"username": "Rick Astley"}, settings=WITH_YOUTUBE_RULE)
    assert name == "#rick-astley Never Gonna Give You Up #youtube.mp4"


def test_build_name_without_page_value_drops_variable_with_its_prefix():
    assert build(settings=WITH_YOUTUBE_RULE) == "Never Gonna Give You Up #youtube.mp4"


def test_build_name_without_page_value_writes_fallback():
    username = PageVariable("username", CHANNEL_XPATH, USERNAME.style, fallback="unknown")
    rule = NamingRule("YouTube", ("*.youtube.com",), YOUTUBE_RULE.template, (username,))
    name = build(settings=NamingSettings(isEnabled=True, rules=(rule,)))
    assert name == "#unknown Never Gonna Give You Up #youtube.mp4"


def test_build_name_places_separators_toward_name():
    username = PageVariable("username", CHANNEL_XPATH, Style(separator=" - "))
    rule = NamingRule("YouTube", ("*.youtube.com",), "{username}{name}{domain}", (username,))
    domainStyle = Style(case="lower", prefix="#", separator=" ~ ")
    settings = NamingSettings(isEnabled=True, rules=(rule,), domainStyle=domainStyle)
    name = build(variables={"username": "Rick Astley"}, settings=settings)
    assert name == "Rick Astley - Never Gonna Give You Up ~ #youtube.mp4"


def test_build_name_without_name_token_places_separators_after_variables():
    username = PageVariable("username", CHANNEL_XPATH, Style(separator=" - "))
    rule = NamingRule("YouTube", ("*.youtube.com",), "{username}{date}", (username,))
    name = build(variables={"username": "Rick Astley"}, settings=NamingSettings(isEnabled=True, rules=(rule,)))
    assert name == "Rick Astley - 2026-12-14.mp4"


def test_build_name_writes_page_value_literally():
    username = PageVariable("username", CHANNEL_XPATH)
    rule = NamingRule("YouTube", ("*.youtube.com",), "{username} {name}", (username,))
    name = build(variables={"username": "{date}"}, settings=NamingSettings(isEnabled=True, rules=(rule,)))
    assert name == "{date} Never Gonna Give You Up.mp4"


def test_build_name_uses_first_enabled_matching_rule():
    rules = (
        NamingRule("Off", ("*.youtube.com",), "{date} {name}", isEnabled=False),
        NamingRule("Music", ("music.youtube.com",), "{name}"),
        NamingRule("YouTube", ("*.youtube.com",), "{name} {date}"),
    )
    settings = NamingSettings(isEnabled=True, rules=rules)
    assert build(host="music.youtube.com", settings=settings) == SONG
    assert build(host="www.youtube.com", settings=settings) == "Never Gonna Give You Up 2026-12-14.mp4"
    assert build(host="vimeo.com", settings=settings) == "Never Gonna Give You Up #vimeo.mp4"


def test_build_name_with_tag_already_in_name_keeps_name():
    assert build("Song #youtube.mp4") == "Song #youtube.mp4"


def test_build_name_keeps_compound_extension():
    settings = NamingSettings(isEnabled=True, hiddenEndings=(".org",))
    assert build("linux-6.12.tar.gz", "www.kernel.org", settings=settings) == "linux-6.12 #kernel.tar.gz"


def test_build_name_treats_long_text_after_dot_as_name():
    name = build("Never Gonna Give You Up. Official Video")
    assert name == "Never Gonna Give You Up. Official Video #youtube"


def test_build_name_for_folder_keeps_whole_name():
    assert build("Rick Astley Hits Vol.2", isFolder=True) == "Rick Astley Hits Vol.2 #youtube"


def test_build_name_over_limit_shortens_name_and_keeps_tag():
    name = build("x" * 300 + ".mp4")
    assert len(name) == 200
    assert name.endswith("x #youtube.mp4")


@pytest.mark.parametrize(("case", "person", "domain"), [
    ("asIs", "Rick Astley", "youtube.in"),
    ("lower", "rick astley", "youtube.in"),
    ("upper", "RICK ASTLEY", "YOUTUBE.IN"),
    ("capitalized", "Rick astley", "Youtube.in"),
    ("title", "Rick Astley", "Youtube.in"),
    ("kebab", "rick-astley", "youtube-in"),
    ("snake", "rick_astley", "youtube_in"),
    ("pascal", "RickAstley", "YoutubeIn"),
])
def test_style_case_writes_value(case, person, domain):
    assert toStyledText("Rick Astley", Style(case=case)) == person
    assert toStyledText("youtube.in", Style(case=case)) == domain


def test_style_kebab_keeps_uncased_letters_and_emoji():
    assert toStyledText("周杰伦 Jay Chou 🎵", Style(case="kebab")) == "周杰伦-jay-chou-🎵"


def test_domain_style_presets_preview_sample_domain():
    previews = [toStyledText("youtube.in", style) for style in DOMAIN_STYLE_PRESETS]
    assert previews == ["#youtube.in", "[Youtube.in]", "(Youtube.in)", "@youtube.in", "youtube.in", "#youtube-in"]


@pytest.mark.parametrize("case", HOST_MATCH_CASES, ids=lambda case: f"{case['host']}-{case['patterns']}")
def test_match_host_agrees_with_extension(case):
    assert matchHost(case["host"], case["patterns"]) is case["isMatch"]


def test_unknown_tokens_name_misspelled_variable():
    assert unknownTokens("{usrname} {name} {domain} {date}", ["username"]) == ["usrname"]
    assert unknownTokens("{username} {name}", ["username"]) == []


@pytest.mark.parametrize(("text", "expected"), [
    (CHANNEL_XPATH, True),
    ("normalize-space(//h1)", True),
    ("//a[@title='[x']", True),
    ("//a[@id='x'", False),
    ("//a[@id='x]", False),
    ("//a)", False),
    ("", False),
])
def test_is_xpath_checks_quotes_and_brackets(text, expected):
    assert isXPath(text) is expected
