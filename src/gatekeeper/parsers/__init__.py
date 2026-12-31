"""AST and configuration parsers."""

from gatekeeper.parsers.base import (
    SourceParser,
    get_parser,
    register_parser,
    registered_parser_languages,
)
from gatekeeper.parsers.models import (
    Definition,
    DynamicImport,
    FunctionFingerprint,
    ImportedName,
    ImportStatement,
    ParsedFile,
    SuppressionDirective,
)
from gatekeeper.parsers.python_parser import (
    PythonParser,
    module_name_from_path,
    parse_file,
    parse_source,
)
from gatekeeper.parsers.ts_js_parser import (
    TS_JS_EXTENSIONS,
    TsJsParser,
    parse_ts_js_file,
    parse_ts_js_source,
)
from gatekeeper.parsers.ts_js_project import (
    TsJsProjectContext,
    is_app_root_marker,
    is_package_json_name,
    is_ts_js_checked_path,
    is_ts_js_metadata_file,
    is_tsconfig_name,
    load_ts_js_project,
)
from gatekeeper.parsers.tsconfig import (
    TsConfig,
    TsConfigSet,
    TsPathAlias,
    load_tsconfigs,
    strip_jsonc,
)

__all__ = [
    "Definition",
    "DynamicImport",
    "FunctionFingerprint",
    "ImportedName",
    "ImportStatement",
    "ParsedFile",
    "PythonParser",
    "SourceParser",
    "SuppressionDirective",
    "TS_JS_EXTENSIONS",
    "TsConfig",
    "TsConfigSet",
    "TsJsParser",
    "TsJsProjectContext",
    "TsPathAlias",
    "get_parser",
    "is_app_root_marker",
    "is_package_json_name",
    "is_ts_js_checked_path",
    "is_ts_js_metadata_file",
    "is_tsconfig_name",
    "load_ts_js_project",
    "load_tsconfigs",
    "module_name_from_path",
    "parse_file",
    "parse_source",
    "parse_ts_js_file",
    "parse_ts_js_source",
    "register_parser",
    "registered_parser_languages",
    "strip_jsonc",
]
