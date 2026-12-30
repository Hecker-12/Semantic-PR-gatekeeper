"""Sensitive-path detection and heuristic/pattern secret redaction for PR payloads."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import PurePosixPath

REDACTED_PLACEHOLDER = "[REDACTED_SECRET]"

_SENSITIVE_EXACT_NAMES = frozenset(
    {
        ".env",
        ".npmrc",
        ".pypirc",
        ".netrc",
        ".htpasswd",
        "credentials.json",
        "client_secret.json",
        "secrets.json",
        "secrets.yaml",
        "secrets.yml",
        "secrets.toml",
        "secrets.ini",
        "secrets.cfg",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
    }
)
_SENSITIVE_PREFIXES = (
    ".env.",
    "id_rsa.",
    "id_dsa.",
    "id_ecdsa.",
    "id_ed25519.",
    "service-account",
    "service_account",
    "client_secret",
)
_SENSITIVE_SUFFIXES = (
    ".env",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".keystore",
    ".der",
    ".ppk",
    ".secret",
    ".secrets",
    ".kdbx",
)

_PRIVATE_KEY_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)
_DIFF_PRIVATE_KEY_BLOCK_RE = re.compile(
    r"(?m)^[+\- ]?-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----[^\r\n]*"
)
_DIFF_PRIVATE_KEY_UNCLOSED_RE = re.compile(
    r"(?m)^[+\- ]?-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*\Z"
)
_PRIVATE_KEY_HEADER_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
_TOKEN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\b(?:gh[pousr]_[0-9A-Za-z]{20,}|github_pat_[0-9A-Za-z_]{20,})\b"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bsk-(?:ant-)?[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\b(?:(?:sk|rk)_(?:live|test)|pk_live|rk)_[0-9A-Za-z_]{12,}\b"),
    re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),
    re.compile(r"\beyJ[0-9A-Za-z_-]{8,}\.eyJ[0-9A-Za-z_-]{8,}\.[0-9A-Za-z_-]{8,}\b"),
)
_URL_CREDENTIAL_RE = re.compile(
    r"""(?P<prefix>[A-Za-z][A-Za-z0-9+.\-]*://[^:/?#\s"'<>]*:)(?P<password>[^/\s"'<>]+)(?P<at>@)"""
)
_BEARER_RE = re.compile(r"(?i)(\bBearer\s+)([A-Za-z0-9._~+/=-]{16,})")
_BASIC_AUTH_RE = re.compile(r"(?i)(\bBasic\s+)([A-Za-z0-9+/=]{8,})")
_SECRET_KEY_PART_RE = re.compile(
    r"(?i)(?:api[_-]?key|apikey|secret|password|passwd|pwd|"
    r"private[_-]?key|access[_-]?key|client[_-]?secret|credential|auth[_-]?key|"
    r"(?<![a-z])token(?![a-z]))"
)
_STRING_LITERAL_RE = re.compile(
    r"""(?<![A-Za-z0-9_])(?P<prefix>[rubfRUBF]{0,2})(?P<quote>\"\"\"|'''|"|')(?P<value>(?:\\.|(?!\2)[\s\S])*?)(?P=quote)"""
)
_SINGLE_LINE_STRING_RE = re.compile(
    r"""(?<![A-Za-z0-9_])(?P<prefix>[rubfRUBF]{0,2})(?P<quote>\"\"\"|'''|"|')(?P<value>(?:\\.|(?!\2)[^\r\n])*?)(?P=quote)"""
)
_TRIPLE_QUOTE_OPEN_RE = re.compile(
    r"""(?<![A-Za-z0-9_])(?P<prefix>[rubfRUBF]{0,2})(?P<quote>\"\"\"|''')"""
)
_ENV_LOOKUP_PREFIX_RE = re.compile(
    r"""(?i)(?:os\.getenv|os\.environ\.get|getenv)\(\s*$|os\.environ\[\s*$|environ\[\s*$"""
)
_TYPE_ANNOTATION = r"""[A-Za-z_][A-Za-z0-9_.\[\],'"?]*(?:\s*\|\s*[A-Za-z_][A-Za-z0-9_.\[\],'"?]*)*"""
_RECEIVER_ASSIGN_RE = re.compile(
    r"""(?<![=!<>A-Za-z0-9_.])(?P<name>[A-Za-z_][A-Za-z0-9_.]*)\s*(?::\s*"""
    + _TYPE_ANNOTATION
    + r"""\s*)?(?<![=!<>])=(?!=)\s*"""
)
_RECEIVER_SUBSCRIPT_RE = re.compile(
    r"""\[\s*(?P<quote>["'])(?P<key>[^"'\r\n]+)(?P=quote)\s*\]\s*(?<![=!<>])=(?!=)\s*"""
)
_RECEIVER_DICT_KEY_RE = re.compile(
    r"""(?P<quote>["'])(?P<key>[^"'\r\n]+)(?P=quote)\s*:\s*"""
)
_RECEIVER_YAML_KEY_RE = re.compile(
    r"""^\s*[+\- ]?(?P<key>[A-Za-z0-9_.-]+)\s*:\s*"""
)
_RECEIVER_GETENV_FALLBACK_RE = re.compile(
    r"""(?i)(?:os\.getenv|os\.environ\.get|getenv)\(\s*(?P<quote>["'])(?P<key>[^"'\r\n]+)(?P=quote)\s*,\s*"""
)
_RECEIVER_ENVIRON_OR_RE = re.compile(
    r"""(?i)(?:os\.environ|environ)\[\s*(?P<quote>["'])(?P<key>[^"'\r\n]+)(?P=quote)\s*\]\s*or\s+"""
)
_PYTHON_CONTROL_KEYWORDS = frozenset(
    {"if", "elif", "for", "while", "def", "class", "with", "except", "try", "else", "finally", "match", "case"}
)
_UNQUOTED_VALUE_RE = re.compile(
    r"""(?m)^(?P<prefix>\s*[+\- ]?(?:export\s+)?["']?[A-Za-z0-9_.-]+["']?\s*[:=]\s*)(?P<value>[^\s"'`,;)}\](\[]{12,}+)(?!\s*[\(\[])"""
)
_ORDINARY_URL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*://[^@\s]+$")
_ISO_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")
_VERSION_RE = re.compile(r"^(?:[A-Za-z]+)?v?\d+\.\d+[\dA-Za-z.\-]*$")
_PKG_SPEC_RE = re.compile(r"^[A-Za-z0-9_.\-]+(?:==|!=|>=|<=|~=|===|>|<)\d")
_TEMPLATE_EXPR_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_.]*\}")
_DOTTED_MODULE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+$")
_WIN_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
_FILE_PATH_EXTENSIONS = frozenset(
    {
        ".py", ".pyi", ".md", ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg",
        ".txt", ".sh", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".sql",
        ".xml", ".csv", ".log", ".lock", ".rst", ".pdf", ".png", ".svg", ".jpg",
        ".jpeg", ".gif", ".env", ".key", ".pem", ".whl", ".zip", ".gz", ".tar",
        ".bat", ".ps1", ".exe", ".so", ".dll",
    }
)
_HIGH_ENTROPY_THRESHOLD = 3.5
_ASSIGNMENT_RE = re.compile(
    r"""(?i)(?P<prefix>["']?[A-Za-z0-9_.-]*(?:api[_-]?key|apikey|secret|password|passwd|pwd|"""
    r"""token|private[_-]?key|access[_-]?key|client[_-]?secret|credential|auth[_-]?key)"""
    r"""[A-Za-z0-9_.-]*["']?\s*(?:[:]\s*"""
    + _TYPE_ANNOTATION
    + r"""\s*=|[:=])\s*)(?:"""
    r""""(?P<dq_val>(?:\\.|[^"\\\r\n])+)"|"""
    r"""'(?P<sq_val>(?:\\.|[^'\\\r\n])+)'|"""
    r"""(?P<unquoted>[^\s"'`,;)}\](\[]{6,}+)(?!\s*[\(\[])"""
    r""")"""
)
_PLACEHOLDER_PREFIXES = (
    "your_",
    "your-",
    "replace_",
    "replace-",
    "example",
    "changeme",
    "dummy",
    "fake_",
    "fake-",
    "placeholder",
    "redacted",
    "sample",
    "os.environ",
    "os.getenv",
    "env.",
    "process.env",
    "getenv(",
    "environ[",
    "settings.",
    "config.",
    "self.",
    "cls.",
    "${",
    "$",
    "<",
)
_URL_PLACEHOLDER_PREFIXES = (
    "your_",
    "your-",
    "replace_",
    "replace-",
    "example",
    "changeme",
    "dummy",
    "fake_",
    "fake-",
    "placeholder",
    "redacted",
    "sample",
    "${",
    "$",
    "<",
)
_PLACEHOLDER_EXACT = frozenset(
    {
        "none",
        "null",
        "true",
        "false",
        "undefined",
        "changeme",
        "password",
        "secret",
        "token",
        "********",
        "xxxxxxxx",
    }
)


def normalize_rel_path(path: str) -> str:
    """Normalize separators and leading `./` for consistent diff-path matching."""
    cleaned = path.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def is_sensitive_path(rel_path: str) -> bool:
    """Return True if `rel_path` matches a `.env`, key, certificate, or credential file."""
    normalized = normalize_rel_path(rel_path)
    if not normalized:
        return False
    basename = PurePosixPath(normalized).name.lower()
    if basename in _SENSITIVE_EXACT_NAMES:
        return True
    if any(basename.startswith(prefix) for prefix in _SENSITIVE_PREFIXES):
        return True
    if any(basename.endswith(suffix) for suffix in _SENSITIVE_SUFFIXES):
        return True
    return False


def _looks_like_placeholder(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return True
    lowered = stripped.lower()
    if lowered == REDACTED_PLACEHOLDER.lower():
        return True
    if lowered in _PLACEHOLDER_EXACT:
        return True
    if any(lowered.startswith(prefix) for prefix in _PLACEHOLDER_PREFIXES):
        return True
    if stripped.startswith("{") and stripped.endswith("}"):
        return True
    if len(set(lowered)) <= 1:
        return True
    return False


def _looks_like_url_placeholder(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return True
    lowered = stripped.lower()
    if lowered == REDACTED_PLACEHOLDER.lower():
        return True
    if any(lowered.startswith(prefix) for prefix in _URL_PLACEHOLDER_PREFIXES):
        return True
    if stripped.startswith("{") and stripped.endswith("}"):
        return True
    if len(set(lowered)) <= 1:
        return True
    return False


def _shannon_entropy(text: str) -> float:
    length = len(text)
    if length == 0:
        return 0.0
    counts = Counter(text)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _looks_like_file_path(value: str) -> bool:
    if value.startswith(("./", "../", "/", "~/")) or _WIN_PATH_RE.match(value):
        return True
    if "/" not in value and "\\" not in value:
        return False
    lowered = value.lower()
    if any(lowered.endswith(ext) for ext in _FILE_PATH_EXTENSIONS):
        return True
    segments = [seg for seg in re.split(r"[\\/]+", value) if seg]
    if segments and all(re.fullmatch(r"[a-z0-9_.-]+", seg) for seg in segments):
        return True
    return False


def _looks_random_secret(value: str) -> bool:
    """Return True for 12+ char spaceless values that look random/high-entropy."""
    if len(value) < 12:
        return False
    if any(ch.isspace() for ch in value):
        return False
    if _looks_like_placeholder(value):
        return False
    if _ORDINARY_URL_RE.match(value):
        return False
    if _ISO_TIMESTAMP_RE.match(value):
        return False
    if _VERSION_RE.match(value):
        return False
    if _PKG_SPEC_RE.match(value):
        return False
    if _TEMPLATE_EXPR_RE.search(value):
        return False
    if _DOTTED_MODULE_RE.match(value):
        return False
    if _looks_like_file_path(value):
        return False

    has_lower = any(ch.islower() for ch in value)
    has_upper = any(ch.isupper() for ch in value)
    has_digit = any(ch.isdigit() for ch in value)
    has_symbol = any(not ch.isalnum() for ch in value)
    class_count = int(has_lower) + int(has_upper) + int(has_digit) + int(has_symbol)
    if class_count < 3:
        return False

    has_secret_symbol = any(not ch.isalnum() and ch not in "._-" for ch in value)
    if not has_secret_symbol:
        if not (has_lower and has_upper):
            return False
        digit_count = sum(1 for ch in value if ch.isdigit())
        if digit_count < 2:
            return False

    return _shannon_entropy(value) >= _HIGH_ENTROPY_THRESHOLD


def _name_has_secret_keyword(name: str) -> bool:
    """Return True if an identifier/key name contains a secret keyword.

    Inspects only the final segment of dotted names (so `token.type` -> `type`
    is False) and excludes plural `tokens`.
    """
    last_segment = name.rsplit(".", 1)[-1]
    if not last_segment:
        return False
    split_camel = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", last_segment)
    return _SECRET_KEY_PART_RE.search(split_camel) is not None


def _string_spans(line: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _SINGLE_LINE_STRING_RE.finditer(line)]


def _pos_in_spans(pos: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(start <= pos < end for start, end in spans)


def _paren_depth_at(line: str, pos: int, str_spans: Sequence[tuple[int, int]]) -> int:
    depth = 0
    for idx in range(pos):
        if _pos_in_spans(idx, str_spans):
            continue
        ch = line[idx]
        if ch in "([{":
            depth += 1
        elif ch in ")]}" and depth > 0:
            depth -= 1
    return depth


def _find_value_span_end(line: str, start: int, *, stop_on_comma: bool) -> int:
    """Find the end offset of a receiver's value expression on a single line."""
    length = len(line)
    idx = start
    depth = 0
    active_quote: str | None = None

    while idx < length:
        ch = line[idx]
        if active_quote is not None:
            if ch == "\\" and idx + 1 < length:
                idx += 2
                continue
            if line.startswith(active_quote, idx):
                idx += len(active_quote)
                active_quote = None
                continue
            idx += 1
            continue

        if ch in ("\r", "\n"):
            break
        if line.startswith('"""', idx) or line.startswith("'''", idx):
            active_quote = line[idx : idx + 3]
            idx += 3
            continue
        if ch in ('"', "'"):
            active_quote = ch
            idx += 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and ch == ";":
            break
        elif depth == 0 and stop_on_comma and ch == ",":
            break
        idx += 1

    return idx


def _collect_secret_value_spans(line: str) -> list[tuple[int, int]]:
    """Return merged `(start, end)` value spans whose receiver has a secret keyword."""
    str_spans = _string_spans(line)
    raw_spans: list[tuple[int, int]] = []

    for m in _RECEIVER_ASSIGN_RE.finditer(line):
        if _pos_in_spans(m.start(), str_spans):
            continue
        if not _name_has_secret_keyword(m.group("name")):
            continue
        stop_comma = _paren_depth_at(line, m.start(), str_spans) > 0
        raw_spans.append((m.end(), _find_value_span_end(line, m.end(), stop_on_comma=stop_comma)))

    for m in _RECEIVER_SUBSCRIPT_RE.finditer(line):
        if _pos_in_spans(m.start(), str_spans):
            continue
        if not _name_has_secret_keyword(m.group("key")):
            continue
        raw_spans.append((m.end(), _find_value_span_end(line, m.end(), stop_on_comma=False)))

    for m in _RECEIVER_DICT_KEY_RE.finditer(line):
        if not _name_has_secret_keyword(m.group("key")):
            continue
        raw_spans.append((m.end(), _find_value_span_end(line, m.end(), stop_on_comma=True)))

    yaml_m = _RECEIVER_YAML_KEY_RE.match(line)
    if yaml_m is not None:
        key = yaml_m.group("key")
        if key.lower() not in _PYTHON_CONTROL_KEYWORDS and _name_has_secret_keyword(key):
            # Ignore Python type annotations already handled by `_RECEIVER_ASSIGN_RE`.
            rest = line[yaml_m.end() :]
            if not re.match(r"^" + _TYPE_ANNOTATION + r"\s*=", rest):
                raw_spans.append((yaml_m.end(), _find_value_span_end(line, yaml_m.end(), stop_on_comma=False)))

    for m in _RECEIVER_GETENV_FALLBACK_RE.finditer(line):
        if _pos_in_spans(m.start(), str_spans):
            continue
        if not _name_has_secret_keyword(m.group("key")):
            continue
        raw_spans.append((m.end(), _find_value_span_end(line, m.end(), stop_on_comma=True)))

    for m in _RECEIVER_ENVIRON_OR_RE.finditer(line):
        if _pos_in_spans(m.start(), str_spans):
            continue
        if not _name_has_secret_keyword(m.group("key")):
            continue
        raw_spans.append((m.end(), _find_value_span_end(line, m.end(), stop_on_comma=False)))

    if not raw_spans:
        return []

    raw_spans.sort()
    merged: list[tuple[int, int]] = [raw_spans[0]]
    for start, end in raw_spans[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _redact_secret_keyword_literals(
    text: str,
    *,
    redact_unclosed_triple: bool = False,
) -> tuple[str, int]:
    """Redact string literals assigned to a secret-named receiver."""
    if not _SECRET_KEY_PART_RE.search(re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)):
        return text, 0

    count = 0
    lines = text.splitlines(keepends=True)
    out_parts: list[str] = []
    idx = 0

    while idx < len(lines):
        line = lines[idx]
        value_spans = _collect_secret_value_spans(line)
        if not value_spans:
            out_parts.append(line)
            idx += 1
            continue

        triple_handled = False
        for m_open in _TRIPLE_QUOTE_OPEN_RE.finditer(line):
            if not _pos_in_spans(m_open.start(), value_spans):
                continue
            quote = m_open.group("quote")
            after_open_in_line = line[m_open.end() :]
            if quote in after_open_in_line:
                continue
            prefix_ctx = line[: m_open.start()]
            if _ENV_LOOKUP_PREFIX_RE.search(prefix_ctx):
                continue

            close_line_idx: int | None = None
            close_pos = -1
            for scan_idx in range(idx + 1, len(lines)):
                found = lines[scan_idx].find(quote)
                if found != -1:
                    close_line_idx = scan_idx
                    close_pos = found
                    break

            if close_line_idx is not None:
                opening_prefix = line[: m_open.end()]
                closing_suffix = lines[close_line_idx][close_pos:]
                out_parts.append(f"{opening_prefix}{REDACTED_PLACEHOLDER}{closing_suffix}")
                count += 1
                idx = close_line_idx + 1
                triple_handled = True
                break
            if redact_unclosed_triple:
                opening_prefix = line[: m_open.end()]
                out_parts.append(f"{opening_prefix}{REDACTED_PLACEHOLDER}")
                count += 1
                idx = len(lines)
                triple_handled = True
                break

        if triple_handled:
            continue

        def _lit_sub(match: re.Match[str]) -> str:
            nonlocal count
            if not _pos_in_spans(match.start(), value_spans):
                return match.group(0)
            val = match.group("value")
            if _looks_like_placeholder(val):
                return match.group(0)
            before = line[: match.start()]
            if _ENV_LOOKUP_PREFIX_RE.search(before):
                return match.group(0)
            after = line[match.end() :]
            if re.match(r"^\s*:", after):
                return match.group(0)
            count += 1
            return f"{match.group('prefix')}{match.group('quote')}{REDACTED_PLACEHOLDER}{match.group('quote')}"

        out_parts.append(_SINGLE_LINE_STRING_RE.sub(_lit_sub, line))
        idx += 1

    return "".join(out_parts), count


def _redact_high_entropy_values(
    text: str,
    *,
    redact_unquoted: bool = True,
) -> tuple[str, int]:
    """Backstop: redact random-looking 12+ char spaceless values regardless of key name."""
    count = 0

    def _str_entropy_sub(match: re.Match[str]) -> str:
        nonlocal count
        val = match.group("value")
        if not _looks_random_secret(val):
            return match.group(0)
        count += 1
        return f"{match.group('prefix')}{match.group('quote')}{REDACTED_PLACEHOLDER}{match.group('quote')}"

    out = _STRING_LITERAL_RE.sub(_str_entropy_sub, text)

    if not redact_unquoted:
        return out, count

    def _unquoted_entropy_sub(match: re.Match[str]) -> str:
        nonlocal count
        val = match.group("value")
        if not _looks_random_secret(val):
            return match.group(0)
        count += 1
        return f"{match.group('prefix')}{REDACTED_PLACEHOLDER}"

    out = _UNQUOTED_VALUE_RE.sub(_unquoted_entropy_sub, out)
    return out, count


def redact_secrets(
    text: str,
    *,
    extra_secrets: Iterable[str] = (),
    _redact_unclosed_triple: bool = False,
    redact_unquoted: bool = True,
) -> tuple[str, int]:
    """Redact likely secrets and exact known secret values from `text`.

    Returns `(redacted_text, replacement_count)`.
    """
    if not text:
        return text, 0

    count = 0
    out = text

    for secret in extra_secrets:
        if secret and len(secret) >= 6 and secret in out:
            occurrences = out.count(secret)
            out = out.replace(secret, REDACTED_PLACEHOLDER)
            count += occurrences

    out, n = _PRIVATE_KEY_BLOCK_RE.subn(REDACTED_PLACEHOLDER, out)
    count += n
    out, n = _PRIVATE_KEY_HEADER_RE.subn(REDACTED_PLACEHOLDER, out)
    count += n

    for pattern in _TOKEN_PATTERNS:
        out, n = pattern.subn(REDACTED_PLACEHOLDER, out)
        count += n

    def _url_sub(match: re.Match[str]) -> str:
        nonlocal count
        password = match.group("password")
        if _looks_like_url_placeholder(password):
            return match.group(0)
        count += 1
        return f"{match.group('prefix')}{REDACTED_PLACEHOLDER}{match.group('at')}"

    out = _URL_CREDENTIAL_RE.sub(_url_sub, out)

    def _auth_header_sub(match: re.Match[str]) -> str:
        nonlocal count
        token = match.group(2)
        if _looks_like_placeholder(token):
            return match.group(0)
        count += 1
        return f"{match.group(1)}{REDACTED_PLACEHOLDER}"

    out = _BEARER_RE.sub(_auth_header_sub, out)
    out = _BASIC_AUTH_RE.sub(_auth_header_sub, out)

    out, n = _redact_secret_keyword_literals(
        out,
        redact_unclosed_triple=_redact_unclosed_triple,
    )
    count += n

    def _assignment_sub(match: re.Match[str]) -> str:
        nonlocal count
        dq_val = match.group("dq_val")
        sq_val = match.group("sq_val")
        if dq_val is not None:
            if _looks_like_placeholder(dq_val):
                return match.group(0)
            count += 1
            return f'{match.group("prefix")}"{REDACTED_PLACEHOLDER}"'
        if sq_val is not None:
            if _looks_like_placeholder(sq_val):
                return match.group(0)
            count += 1
            return f"{match.group('prefix')}'{REDACTED_PLACEHOLDER}'"
        unquoted = match.group("unquoted")
        if not redact_unquoted or unquoted is None or _looks_like_placeholder(unquoted):
            return match.group(0)
        count += 1
        return f"{match.group('prefix')}{REDACTED_PLACEHOLDER}"

    out = _ASSIGNMENT_RE.sub(_assignment_sub, out)

    out, n = _redact_high_entropy_values(out, redact_unquoted=redact_unquoted)
    count += n
    return out, count


def hunk_has_likely_secret(
    hunk_text: str,
    *,
    extra_secrets: Iterable[str] = (),
) -> bool:
    """Return True if a unified diff hunk appears to contain a secret."""
    _, count = redact_secrets(hunk_text, extra_secrets=extra_secrets)
    return count > 0


def redact_diff_hunk(
    hunk_text: str,
    *,
    extra_secrets: Iterable[str] = (),
    is_python: bool = False,
) -> tuple[str, int]:
    """Redact full private key blocks (closed or unclosed) and secret lines only.

    Non-secret surrounding lines in the hunk are preserved. For `.py` diffs,
    unquoted expressions and `@@` hunk headers are never redacted.
    """
    if not hunk_text:
        return hunk_text, 0

    count = 0
    out, n = _DIFF_PRIVATE_KEY_BLOCK_RE.subn(REDACTED_PLACEHOLDER, hunk_text)
    count += n
    out, n = _DIFF_PRIVATE_KEY_UNCLOSED_RE.subn(REDACTED_PLACEHOLDER, out)
    count += n

    out, n = _redact_secret_keyword_literals(out, redact_unclosed_triple=True)
    count += n

    redacted_lines: list[str] = []
    for line in out.splitlines(keepends=True):
        if is_python and line.startswith("@@ "):
            redacted_line = line
            for secret in extra_secrets:
                if secret and len(secret) >= 6 and secret in redacted_line:
                    occ = redacted_line.count(secret)
                    redacted_line = redacted_line.replace(secret, REDACTED_PLACEHOLDER)
                    count += occ
            for pattern in _TOKEN_PATTERNS:
                redacted_line, tn = pattern.subn(REDACTED_PLACEHOLDER, redacted_line)
                count += tn
            redacted_lines.append(redacted_line)
            continue
        redacted_line, line_count = redact_secrets(
            line,
            extra_secrets=extra_secrets,
            redact_unquoted=not is_python,
        )
        redacted_lines.append(redacted_line)
        count += line_count
    return "".join(redacted_lines), count


def scrub_message(message: str, api_key: str | None) -> str:
    """Ensure warnings/errors never leak an API key or likely secrets."""
    extra = (api_key,) if api_key else ()
    scrubbed, _ = redact_secrets(message, extra_secrets=extra)
    return scrubbed
