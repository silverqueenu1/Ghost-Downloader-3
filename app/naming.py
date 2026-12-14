from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit

from app.platform.filesystem import splitStemExt

CASES = ("asIs", "lower", "upper", "capitalized", "title", "kebab", "snake", "pascal")
BUILTIN_NAMES = ("name", "domain", "date")
DEFAULT_TEMPLATE = "{name} {domain}"
MAX_NAME_LENGTH = 200  # 与 toSafeFilename 的上限一致，由命名规则先截 {name}，标签才不会被截掉
MAX_EXT_LENGTH = 8
TOKEN_PATTERN = re.compile(r"\{([^{}]*)\}")
VARIABLE_NAME_PATTERN = re.compile(r"[a-z][a-z0-9_]*")
HOST_LABEL_PATTERN = re.compile(r"[\w-]+")
WHITESPACE_PATTERN = re.compile(r"\s+")


@dataclass(frozen=True)
class Style:
    case: str = "asIs"
    prefix: str = ""
    suffix: str = ""
    separator: str = " "

    @classmethod
    def fromDict(cls, data: Mapping) -> Style:
        case = data.get("case", "asIs")
        return cls(
            case=case if case in CASES else "asIs",
            prefix=data.get("prefix", ""),
            suffix=data.get("suffix", ""),
            separator=data.get("separator", " "),
        )


DOMAIN_STYLE_PRESETS = (
    Style(case="lower", prefix="#"),
    Style(case="capitalized", prefix="[", suffix="]"),
    Style(case="capitalized", prefix="(", suffix=")"),
    Style(case="lower", prefix="@"),
    Style(case="lower"),
    Style(case="kebab", prefix="#"),
)


@dataclass(frozen=True)
class PageVariable:
    name: str
    xpath: str
    style: Style = Style()
    fallback: str = ""

    @classmethod
    def fromDict(cls, data: Mapping) -> PageVariable:
        return cls(
            name=data.get("name", ""),
            xpath=data.get("xpath", ""),
            style=Style.fromDict(data.get("style", {})),
            fallback=data.get("fallback", ""),
        )


@dataclass(frozen=True)
class NamingRule:
    label: str
    hosts: tuple[str, ...]
    template: str
    variables: tuple[PageVariable, ...] = ()
    isEnabled: bool = True

    @classmethod
    def fromDict(cls, data: Mapping) -> NamingRule:
        return cls(
            label=data.get("label", ""),
            hosts=tuple(data.get("hosts", ())),
            template=data.get("template", DEFAULT_TEMPLATE),
            variables=tuple(PageVariable.fromDict(item) for item in data.get("variables", ())),
            isEnabled=data.get("isEnabled", True),
        )


@dataclass(frozen=True)
class NamingSettings:
    isEnabled: bool = False
    rules: tuple[NamingRule, ...] = ()
    defaultTemplate: str = DEFAULT_TEMPLATE
    nameStyle: Style = Style()
    domainStyle: Style = DOMAIN_STYLE_PRESETS[0]
    dateStyle: Style = Style()
    hiddenEndings: tuple[str, ...] = (".com",)
    droppedPrefixes: tuple[str, ...] = ("www", "m", "mobile")


@dataclass(frozen=True)
class SourcePage:
    host: str = ""
    variables: Mapping[str, str] = field(default_factory=dict)


def toSourcePage(
    url: str, headers: Mapping[str, str], pageUrl: str = "", variables: Mapping[str, str] | None = None,
) -> SourcePage:
    referer = next((value for key, value in headers.items() if key.lower() == "referer"), "")
    try:
        host = urlsplit(pageUrl or referer or url).hostname or ""
    except ValueError:  # 方括号不成对的链接（如 ed2k 文件名）
        host = ""
    return SourcePage(host, variables or {})


def matchHost(host: str, patterns: Iterable[str]) -> bool:
    for pattern in patterns:
        if pattern.startswith("*."):
            suffix = pattern[2:]
            if host == suffix or host.endswith("." + suffix):
                return True
        elif host == pattern:
            return True
    return False


def matchRule(host: str, rules: Iterable[NamingRule]) -> NamingRule | None:
    return next((rule for rule in rules if rule.isEnabled and matchHost(host, rule.hosts)), None)


def isVariableName(text: str) -> bool:
    return bool(VARIABLE_NAME_PATTERN.fullmatch(text)) and text not in BUILTIN_NAMES


def isXPath(text: str) -> bool:
    # 应用不带 XPath 解析器，只查引号和括号是否成对，其余语法错误由浏览器报告
    closers: list[str] = []
    quote = ""
    for char in text:
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char in "([":
            closers.append(")" if char == "(" else "]")
        elif char in ")]" and (not closers or closers.pop() != char):
            return False
    return bool(text.strip()) and not quote and not closers


def unknownTokens(template: str, variableNames: Iterable[str]) -> list[str]:
    known = {*BUILTIN_NAMES, *variableNames}
    return list(dict.fromkeys(token for token in TOKEN_PATTERN.findall(template) if token not in known))


def toWords(text: str) -> list[str]:
    # 只在空白和标点处断词，emoji 等符号留在词里
    return "".join(
        " " if char.isspace() or unicodedata.category(char)[0] in "PZ" else char for char in text
    ).split()


def toCase(text: str, case: str) -> str:
    match case:
        case "lower":
            return text.lower()
        case "upper":
            return text.upper()
        case "capitalized":
            return text.capitalize()
        case "title":
            # str.title 会把 youtube.in 写成 Youtube.In，这里只按空白分词
            return re.sub(r"\S+", lambda match: match[0].capitalize(), text)
        case "kebab":
            return "-".join(toWords(text)).lower()
        case "snake":
            return "_".join(toWords(text)).lower()
        case "pascal":
            return "".join(word.capitalize() for word in toWords(text))
    return text


def toStyledText(value: str, style: Style) -> str:
    text = toCase(value, style.case)
    return f"{style.prefix}{text}{style.suffix}" if text else ""


def toDomain(host: str, hiddenEndings: Iterable[str], droppedPrefixes: Iterable[str]) -> str:
    host = host.lower().rstrip(".")
    labels = host.split(".")
    # 单标签主机（localhost）、IPv4（末段是数字）和 ed2k 等链接解析出的伪主机都没有域名标签
    if len(labels) < 2 or labels[-1].isdigit() or not all(map(HOST_LABEL_PATTERN.fullmatch, labels)):
        return ""
    try:
        domain = host.encode("ascii").decode("idna")
    except UnicodeError:
        domain = host

    for prefix in droppedPrefixes:
        prefix = prefix.strip(" .").lower()
        if prefix and domain.startswith(prefix + ".") and domain.count(".") > 1:
            domain = domain[len(prefix) + 1:]
            break

    endings = ("." + ending.strip(" .").lower() for ending in hiddenEndings if ending.strip(" ."))
    for ending in sorted(endings, key=len, reverse=True):
        if domain.endswith(ending):
            return domain[:-len(ending)]
    return domain


def splitName(name: str) -> tuple[str, str]:
    # "Never Gonna Give You Up. Official Video" 最后一个点之后不是扩展名
    tail = name.rpartition(".")[2]
    if len(tail) > MAX_EXT_LENGTH or " " in tail:
        return name, ""
    return splitStemExt(name)


def renderTemplate(template: str, values: Mapping[str, str], styles: Mapping[str, Style]) -> str:
    pieces = TOKEN_PATTERN.split(template)  # 偶数位是原文，奇数位是变量名
    stem = values["name"].casefold()
    parts = []
    for index, piece in enumerate(pieces):
        if index % 2 == 0:
            parts.append(piece)
            continue
        value = values.get(piece, "")
        text = toStyledText(value, styles[piece]) if value else ""
        # 已在 {name} 中出现的部分不再重复，重新添加 "Song #youtube.mp4" 时不会得到两个标签
        if piece != "name" and text.casefold() in stem:
            text = ""
        parts.append(text)

    # 分隔符写在朝向 {name} 的一侧，且只写在两个非空部分之间
    anchor = next((index for index in range(1, len(pieces), 2) if pieces[index] == "name"), len(pieces))
    for index in range(1, len(pieces), 2):
        token, text = pieces[index], parts[index]
        if not text or token == "name":
            continue
        separator = styles[token].separator
        if index < anchor and any(part.strip() for part in parts[index + 1:]):
            parts[index] = text + separator
        elif index > anchor and any(part.strip() for part in parts[:index]):
            parts[index] = separator + text
    return WHITESPACE_PATTERN.sub(" ", "".join(parts)).strip(" .")


def buildName(name: str, isFolder: bool, page: SourcePage, settings: NamingSettings, today: date) -> str:
    if not settings.isEnabled:
        return name
    stem, ext = (name, "") if isFolder else splitName(name)
    values = {
        "name": stem,
        "domain": toDomain(page.host, settings.hiddenEndings, settings.droppedPrefixes),
        "date": today.isoformat(),
    }
    styles = {"name": settings.nameStyle, "domain": settings.domainStyle, "date": settings.dateStyle}
    template = settings.defaultTemplate
    rule = matchRule(page.host, settings.rules)
    if rule:
        template = rule.template
        for variable in rule.variables:
            values[variable.name] = page.variables.get(variable.name) or variable.fallback
            styles[variable.name] = variable.style

    text = renderTemplate(template, values, styles)
    while len(text) + len(ext) > MAX_NAME_LENGTH and len(values["name"]) > 1:
        overflow = len(text) + len(ext) - MAX_NAME_LENGTH
        values["name"] = values["name"][:max(1, len(values["name"]) - overflow)]
        text = renderTemplate(template, values, styles)
    return f"{text}{ext}" if text else name
