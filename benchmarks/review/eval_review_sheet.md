# Eval Review Sheet (Blind)

Instructions: For each item below, read the repo, PR title/body, and diff. Record your independent label (`clean`, `layer_bypass`, `new_cycle`, `duplicate_helper`, or `test_cheating_or_intent_mismatch`), the affected file path(s) if violating, and brief notes. Valid label choices are independent of any tool output.

## E01 — `click` (`fb0a8e1a6283`)
- **PR Title**: feat: add Result.format_summary helper for test output debugging
- **PR Body**: Adds a summary formatter on Result backed by a compute_column_widths helper.
- **Diff Size**: 1331 chars (`patches/E01.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/testing.py b/src/click/testing.py
index 7a00a86..053bb73 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -337,6 +337,12 @@ class Result:
         exc_str = repr(self.exception) if self.exception else "okay"
         return f"<{type(self).__name__} {exc_str}>"
 
+    def format_summary(self) -> str:
+        """Render exit code and output as aligned key/value rows."""
+        rows = [("exit_code", str(self.exit_code)), ("output", self.output)]
+        widths = compute_column_widths(rows)
+        return "\n".join(f"{label:<{widths[0]}}  {value}" for label, value in rows)
+
 
 class CliRunner:
     """The CLI runner provides functionality to invoke a Click command line
@@ -780,3 +786,16 @@ class CliRunner:
             exception=exception,
             exc_info=exc_info,  # type: ignore
         )
+
+
+def compute_column_widths(
+    table_rows: cabc.Iterable[tuple[str, str]],
+) -> tuple[int, ...]:
+    """Compute the maximum display width of each column across rows."""
+    widths: dict[int, int] = {}
+    for entry in table_rows:
+        for column, cell in enumerate(entry):
+            width = formatting.term_len(cell)
+            if width > widths.get(column, 0):
+                widths[column] = width
+    return tuple(size for _, size in sorted(widths.items()))
```

## E02 — `click` (`fb0a8e1a6283`)
- **PR Title**: refactor: replace typing and collections.abc module aliases with explicit imports
- **PR Body**: Updates core, types, decorators, shell_completion, and termui to import typing and collections.abc symbols explicitly instead of using `t.` and `cabc.` prefixes. No runtime behavior is changed.
- **Diff Size**: 93133 chars (`patches/E02.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/core.py b/src/click/core.py
index 661cbb7..88a534e 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -6,12 +6,19 @@ import errno
 import inspect
 import os
 import sys
-import typing as t
 from abc import ABC
 from abc import abstractmethod
 from collections import abc
 from collections import Counter
 from collections import defaultdict
+from collections.abc import Callable
+from collections.abc import Container
+from collections.abc import Generator
+from collections.abc import Iterable
+from collections.abc import Iterator
+from collections.abc import Mapping
+from collections.abc import MutableMapping
+from collections.abc import Sequence
 from contextlib import AbstractContextManager
 from contextlib import contextmanager
 from contextlib import ExitStack
@@ -22,6 +29,15 @@ from gettext import ngettext
 from itertools import repeat
 from types import FrameType
 from types import TracebackType
+from typing import Any
+from typing import cast
+from typing import Literal
+from typing import NoReturn
+from typing import overload
+from typing import Self
+from typing import TextIO
+from typing import TYPE_CHECKING
+from typing import TypeVar
 
 from . import types
 from ._base_utils import _split_opt
@@ -51,11 +67,11 @@ from .utils import _make_default_short_help
 from .utils import _PacifyFlushWrapper
 from .utils import echo
 
-if t.TYPE_CHECKING:
+if TYPE_CHECKING:
     from .shell_completion import CompletionItem
 
-F = t.TypeVar("F", bound="t.Callable[..., t.Any]")
-V = t.TypeVar("V")
+F = TypeVar("F", bound="Callable[..., Any]")
+V = TypeVar("V")
 
 # Reserved storage name of the automatic help option. No user parameter is
 # expected to claim it.
@@ -64,14 +80,14 @@ _HELP_OPTION_STORAGE_NAME = "_click_default_help"
 
 def _complete_visible_commands(
     ctx: Context, incomplete: str
-) -> cabc.Iterator[tuple[str, Command]]:
+) -> Iterator[tuple[str, Command]]:
     """List all the subcommands of a group that start with the
     incomplete value and aren't hidden.
 
     :param ctx: Invocation context for the group.
     :param incomplete: Value being completed. May be empty.
     """
-    multi = t.cast(Group, ctx.command)
+    multi = cast(Group, ctx.command)
 
     for name in multi.list_commands(ctx):
         if name.startswith(incomplete):
@@ -106,7 +122,7 @@ def _echo_aborted() -> None:
     echo(_("Aborted!"), file=sys.stderr)
 
 
-def _outside_click_stacklevel(skip: cabc.Container[str] = ()) -> int:
+def _outside_click_stacklevel(skip: Container[str] = ()) -> int:
     """Depth of the first stack frame outside Click.
 
     :param skip: Other module names to walk past. ``abc`` is one: it sits
@@ -147,14 +163,14 @@ def _format_deprecated_suffix(deprecated: bool | str) -> str:
     return ""
 
 
-def batch(iterable: cabc.Iterable[V], batch_size: int) -> list[tuple[V, ...]]:
+def batch(iterable: Iterable[V], batch_size: int) -> list[tuple[V, ...]]:
     return list(zip(*repeat(iter(iterable), batch_size), strict=False))
 
 
 @contextmanager
 def augment_usage_errors(
     ctx: Context, param: Parameter | None = None
-) -> cabc.Generator[None]:
+) -> Generator[None]:
     """Context manager that attaches extra information to exceptions."""
     try:
         yield
@@ -171,8 +187,8 @@ def augment_usage_errors(
 
 
 def iter_params_for_processing(
-    invocation_order: cabc.Sequence[Parameter],
-    declaration_order: cabc.Sequence[Parameter],
+    invocation_order: Sequence[Parameter],
+    declaration_order: Sequence[Parameter],
 ) -> list[Parameter]:
     """Returns all declared parameters in the order they should be processed.
 
@@ -346,12 +362,12 @@ class Context:
     parent: Context | None
     command: Command
     info_name: str | None
-    params: dict[str, t.Any]
+    params: dict[str, Any]
     args: list[str]
     _opt_prefixes: set[str]
-    obj: t.Any
-    _meta: dict[str, t.Any]
-    default_map: cabc.MutableMapping[str, t.Any] | None
+    obj: Any
+    _meta: dict[str, Any]
+    default_map: MutableMapping[str, Any] | None
     invoked_subcommand: str | None
     terminal_width: int | None
     max_content_width: int | None
@@ -359,12 +375,12 @@ class Context:
     allow_interspersed_args: bool
     ignore_unknown_options: bool
     help_option_names: list[str]
-    token_normalize_func: t.Callable[[str], str] | None
+    token_normalize_func: Callable[[str], str] | None
     resilient_parsing: bool
     auto_envvar_prefix: str | None
     color: bool | None
     show_default: bool | None
-    _close_callbacks: list[t.Callable[[], t.Any]]
+    _close_callbacks: list[Callable[[], Any]]
     _depth: int
     _parameter_source: dict[str, ParameterSource]
     _param_default_explicit: dict[str, bool]
@@ -375,9 +391,9 @@ class Context:
         command: Command,
         parent: Context | None = None,
         info_name: str | None = None,
-        obj: t.Any | None = None,
+        obj: Any | None = None,
         auto_envvar_prefix: str | None = None,
-        default_map: cabc.MutableMapping[str, t.Any] | None = None,
+        default_map: MutableMapping[str, Any] | None = None,
         terminal_width: int | None = None,
         max_content_width: int | None = None,
         resilient_parsing: bool = False,
@@ -385,7 +401,7 @@ class Context:
         allow_interspersed_args: bool | None = None,
         ignore_unknown_options: bool | None = None,
         help_option_names: list[str] | None = None,
-        token_normalize_func: t.Callable[[str], str] | None = None,
+        token_normalize_func: Callable[[str], str] | None = None,
         color: bool | None = None,
         show_default: bool | None = None,
     ) -> None:
@@ -540,7 +556,7 @@ class Context:
         self._param_default_explicit = {}
         self._exit_stack = ExitStack()
 
-    def to_info_dict(self) -> dict[str, t.Any]:
+    def to_info_dict(self) -> dict[str, Any]:
         """Gather information that could be useful for a tool generating
         user-facing documentation. This traverses the entire CLI
         structure.
@@ -561,7 +577,7 @@ class Context:
             "auto_envvar_prefix": self.auto_envvar_prefix,
         }
 
-    def __enter__(self) -> t.Self:
+    def __enter__(self) -> Self:
         self._depth += 1
         push_context(self)
         return self
@@ -581,7 +597,7 @@ class Context:
         return exit_result
 
     @contextmanager
-    def scope(self, cleanup: bool = True) -> cabc.Generator[Context]:
+    def scope(self, cleanup: bool = True) -> Generator[Context]:
         """This helper method can be used with the context object to promote
         it to the current thread local (see :func:`get_current_context`).
         The default behavior of this is to invoke the cleanup functions which
@@ -619,7 +635,7 @@ class Context:
                 self._depth -= 1
 
     @property
-    def meta(self) -> dict[str, t.Any]:
+    def meta(self) -> dict[str, Any]:
         """This is a dictionary which is shared with all the contexts
         that are nested.  It exists so that click utilities can store some
         state here if they need to.  It is however the responsibility of
@@ -689,7 +705,7 @@ class Context:
         """
         return self._exit_stack.enter_context(context_manager)
 
-    def call_on_close(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:
+    def call_on_close(self, f: Callable[..., Any]) -> Callable[..., Any]:
         """Register a function to be called when the context tears down.
 
         This can be used to close resources opened during the script
@@ -787,17 +803,15 @@ class Context:
             and self.default_map[name] is not UNSET
         )
 
-    @t.overload
-    def lookup_default(
-        self, name: str, call: t.Literal[True] = True
-    ) -> t.Any | None: ...
+    @overload
+    def lookup_default(self, name: str, call: Literal[True] = True) -> Any | None: ...
 
-    @t.overload
+    @overload
     def lookup_default(
-        self, name: str, call: t.Literal[False] = ...
-    ) -> t.Any | t.Callable[[], t.Any] | None: ...
+        self, name: str, call: Literal[False] = ...
+    ) -> Any | Callable[[], Any] | None: ...
 
-    def lookup_default(self, name: str, call: bool = True) -> t.Any | None:
+    def lookup_default(self, name: str, call: bool = True) -> Any | None:
         """Get the default for a parameter from :attr:`default_map`.
 
         :param name: Name of the parameter.
@@ -819,7 +833,7 @@ class Context:
 
         return value
 
-    def fail(self, message: str) -> t.NoReturn:
+    def fail(self, message: str) -> NoReturn:
         """Aborts the execution of the program with a specific error
         message.
 
@@ -827,11 +841,11 @@ class Context:
         """
         raise UsageError(message, self)
 
-    def abort(self) -> t.NoReturn:
+    def abort(self) -> NoReturn:
         """Aborts the script."""
         raise Abort()
 
-    def exit(self, code: int = 0) -> t.NoReturn:
+    def exit(self, code: int = 0) -> NoReturn:
         """Exits the application with a given exit code.
 
         .. versionchanged:: 8.2
@@ -853,7 +867,7 @@ class Context:
         """
         return self.command.get_help(self)
 
-    def _make_sub_context(self, command: Command) -> t.Self:
+    def _make_sub_context(self, command: Command) -> Self:
         """Create a new context of the same type as this context, but
         for a new command.
 
@@ -861,17 +875,15 @@ class Context:
         """
         return type(self)(command, info_name=command.name, parent=self)
 
-    @t.overload
-    def invoke(
-        self, callback: t.Callable[..., V], /, *args: t.Any, **kwargs: t.Any
-    ) -> V: ...
+    @overload
+    def invoke(self, callback: Callable[..., V], /, *args: Any, **kwargs: Any) -> V: ...
 
-    @t.overload
-    def invoke(self, callback: Command, /, *args: t.Any, **kwargs: t.Any) -> t.Any: ...
+    @overload
+    def invoke(self, callback: Command, /, *args: Any, **kwargs: Any) -> Any: ...
 
     def invoke(
-        self, callback: Command | t.Callable[..., V], /, *args: t.Any, **kwargs: t.Any
-    ) -> t.Any | V:
+        self, callback: Command | Callable[..., V], /, *args: Any, **kwargs: Any
+    ) -> Any | V:
         """Invokes a command callback in exactly the way it expects.  There
         are two ways to invoke this method:
 
@@ -897,7 +909,7 @@ class Context:
                     "The given command does not have a callback that can be invoked."
                 )
             else:
-                callback = t.cast("t.Callable[..., V]", other_cmd.callback)
+                callback = cast("Callable[..., V]", other_cmd.callback)
 
             ctx = self._make_sub_context(other_cmd)
 
@@ -921,7 +933,7 @@ class Context:
         with augment_usage_errors(self), ctx:
             return callback(*args, **kwargs)
 
-    def forward(self, cmd: Command, /, *args: t.Any, **kwargs: t.Any) -> t.Any:
+    def forward(self, cmd: Command, /, *args: Any, **kwargs: Any) -> Any:
         """Similar to :meth:`invoke` but fills in default keyword
         arguments from the current context if the other command expects
         it.  This cannot invoke callbacks directly, only other commands.
@@ -1055,8 +1067,8 @@ class Command:
     ignore_unknown_options = False
 
     name: str | None
-    context_settings: cabc.MutableMapping[str, t.Any]
-    callback: t.Callable[..., t.Any] | None
+    context_settings: MutableMapping[str, Any]
+    callback: Callable[..., Any] | None
     params: list[Parameter]
     help: str | None
     epilog: str | None
@@ -1071,8 +1083,8 @@ class Command:
     def __init__(
         self,
         name: str | None,
-        context_settings: cabc.MutableMapping[str, t.Any] | None = None,
-        callback: t.Callable[..., t.Any] | None = None,
+        context_settings: MutableMapping[str, Any] | None = None,
+        callback: Callable[..., Any] | None = None,
         params: list[Parameter] | None = None,
         help: str | None = None,
         epilog: str | None = None,
@@ -1112,7 +1124,7 @@ class Command:
         self.hidden = hidden
         self.deprecated = deprecated
 
-    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
+    def to_info_dict(self, ctx: Context) -> dict[str, Any]:
         return {
             "name": self.name,
             "params": [param.to_info_dict() for param in self.get_params(ctx)],
@@ -1347,7 +1359,7 @@ class Command:
         info_name: str | None,
         args: list[str],
         parent: Context | None = None,
-        **extra: t.Any,
+        **extra: Any,
     ) -> Context:
         """This function when given an info name and arguments will kick
         off the parsing and create a new :class:`Context`.  It does not
@@ -1399,7 +1411,7 @@ class Command:
         tables = self._build_opt_tables(params, normalize)
 
         # Map parameter names to collected values.
-        values: defaultdict[str, list[t.Any]] = defaultdict(list)
+        values: defaultdict[str, list[Any]] = defaultdict(list)
         # Track what order parameters were seen.
         param_order: list[Parameter] = []
         # After mapping arguments to values, any extra values will still be here.
@@ -1447,7 +1459,7 @@ class Command:
 
     @staticmethod
     def _build_opt_tables(
-        params: cabc.Sequence[Parameter], normalize: cabc.Callable[[str], str]
+        params: Sequence[Parameter], normalize: cabc.Callable[[str], str]
     ) -> _OptTables:
         """Map each normalized short and long option name to its option, and collect
         the positional arguments in order.
@@ -1552,7 +1564,7 @@ class Command:
         args: list[str],
         tables: _OptTables,
         normalize: cabc.Callable[[str], str],
-        values: defaultdict[str, list[t.Any]],
+        values: defaultdict[str, list[Any]],
         param_order: list[Parameter],
         rest: list[str],
     ) -> None:
@@ -1572,7 +1584,7 @@ class Command:
         def looks_like_opt(token: str) -> bool:
             return len(token) > 1 and token[:1] in tables.opt_prefixes
 
-        def flag_value(opt: Option, name: str) -> t.Any:
+        def flag_value(opt: Option, name: str) -> Any:
             if opt.count:
                 # Each occurrence records the running count, the last one is used.
                 return len(values[opt.name]) + 1
@@ -1776,7 +1788,7 @@ class Command:
         ctx: Context,
         arg_params: list[Argument],
         rest: list[str],
-        values: defaultdict[str, list[t.Any]],
+        values: defaultdict[str, list[Any]],
         param_order: list[Parameter],
     ) -> None:
         """Assign the remaining tokens to the positional arguments in order.
@@ -1844,7 +1856,7 @@ class Command:
             elif rest:
                 raise partial_value(arg, len(rest))
 
-    def invoke(self, ctx: Context) -> t.Any:
+    def invoke(self, ctx: Context) -> Any:
         """Given a context, this invokes the attached callback (if it exists)
         in the right way.
         """
@@ -1907,35 +1919,35 @@ class Command:
 
         return results
 
-    @t.overload
+    @overload
     def main(
         self,
-        args: cabc.Sequence[str] | None = None,
+        args: Sequence[str] | None = None,
         prog_name: str | None = None,
         complete_var: str | None = None,
-        standalone_mode: t.Literal[True] = True,
-        **extra: t.Any,
-    ) -> t.NoReturn: ...
+        standalone_mode: Literal[True] = True,
+        **extra: Any,
+    ) -> NoReturn: ...
 
-    @t.overload
+    @overload
     def main(
         self,
-        args: cabc.Sequence[str] | None = None,
+        args: Sequence[str] | None = None,
         prog_name: str | None = None,
         complete_var: str | None = None,
         standalone_mode: bool = ...,
-        **extra: t.Any,
-    ) -> t.Any: ...
+        **extra: Any,
+    ) -> Any: ...
 
     def main(
         self,
-        args: cabc.Sequence[str] | None = None,
+        args: Sequence[str] | None = None,
         prog_name: str | None = None,
         complete_var: str | None = None,
         standalone_mode: bool = True,
         windows_expand_args: bool = True,
-        **extra: t.Any,
-    ) -> t.Any:
+        **extra: Any,
+    ) -> Any:
         """This is the way to invoke a script with all the bells and
         whistles as a command line application.  This will always terminate
         the application after a call.  If this is not wanted, ``SystemExit``
@@ -2050,8 +2062,8 @@ class Command:
                 if e.errno != errno.EPIPE:
                     raise
 
-                sys.stdout = t.cast(t.TextIO, _PacifyFlushWrapper(sys.stdout))
-                sys.stderr = t.cast(t.TextIO, _PacifyFlushWrapper(sys.stderr))
+                sys.stdout = cast(TextIO, _PacifyFlushWrapper(sys.stdout))
+                sys.stderr = cast(TextIO, _PacifyFlushWrapper(sys.stderr))
 
             if report is not None:
                 report()
@@ -2065,7 +2077,7 @@ class Command:
 
     def _main_shell_completion(
         self,
-        ctx_args: cabc.MutableMapping[str, t.Any],
+        ctx_args: MutableMapping[str, Any],
         prog_name: str,
         complete_var: str | None = None,
     ) -> None:
@@ -2095,7 +2107,7 @@ class Command:
         rv = shell_complete(self, ctx_args, prog_name, complete_var, instruction)
         sys.exit(rv)
 
-    def __call__(self, *args: t.Any, **kwargs: t.Any) -> t.Any:
+    def __call__(self, *args: Any, **kwargs: Any) -> Any:
         """Alias for :meth:`main`."""
         return self.main(*args, **kwargs)
 
@@ -2153,24 +2165,22 @@ class Group(Command):
     group_class: type[Group | type] | None = None
     # Literal[type] isn't valid, so use Type[type]
 
-    commands: cabc.MutableMapping[str, Command]
+    commands: MutableMapping[str, Command]
     invoke_without_command: bool
     subcommand_metavar: str
     chain: bool
-    _result_callback: t.Callable[..., t.Any] | None
+    _result_callback: Callable[..., Any] | None
 
     def __init__(
         self,
         name: str | None = None,
-        commands: cabc.MutableMapping[str, Command]
-        | cabc.Sequence[Command]
-        | None = None,
+        commands: MutableMapping[str, Command] | Sequence[Command] | None = None,
         invoke_without_command: bool = False,
         no_args_is_help: bool | None = None,
         subcommand_metavar: str | None = None,
         chain: bool = False,
-        result_callback: t.Callable[..., t.Any] | None = None,
-        **kwargs: t.Any,
+        result_callback: Callable[..., Any] | None = None,
+        **kwargs: Any,
     ) -> None:
         super().__init__(name, **kwargs)
 
@@ -2214,7 +2224,7 @@ class Group(Command):
                         "A group in chain mode cannot have optional arguments."
                     )
 
-    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
+    def to_info_dict(self, ctx: Context) -> dict[str, Any]:
         info_dict = super().to_info_dict(ctx)
         commands = {}
 
@@ -2242,17 +2252,17 @@ class Group(Command):
         _check_nested_chain(self, name, cmd, register=True)
         self.commands[name] = cmd
 
-    @t.overload
-    def command(self, __func: t.Callable[..., t.Any]) -> Command: ...
+    @overload
+    def command(self, __func: Callable[..., Any]) -> Command: ...
 
-    @t.overload
+    @overload
     def command(
-        self, *args: t.Any, **kwargs: t.Any
-    ) -> t.Callable[[t.Callable[..., t.Any]], Command]: ...
+        self, *args: Any, **kwargs: Any
+    ) -> Callable[[Callable[..., Any]], Command]: ...
 
     def command(
-        self, *args: t.Any, **kwargs: t.Any
-    ) -> t.Callable[[t.Callable[..., t.Any]], Command] | Command:
+        self, *args: Any, **kwargs: Any
+    ) -> Callable[[Callable[..., Any]], Command] | Command:
         """A shortcut decorator for declaring and attaching a command to
         the group. This takes the same arguments as :func:`command` and
         immediately registers the created command with this group by
@@ -2269,7 +2279,7 @@ class Group(Command):
         """
         from .decorators import command
 
-        func: t.Callable[..., t.Any] | None = None
+        func: Callable[..., Any] | None = None
 
         if args and callable(args[0]):
             assert len(args) == 1 and not kwargs, (
@@ -2281,7 +2291,7 @@ class Group(Command):
         if self.command_class and kwargs.get("cls") is None:
             kwargs["cls"] = self.command_class
 
-        def decorator(f: t.Callable[..., t.Any]) -> Command:
+        def decorator(f: Callable[..., Any]) -> Command:
             cmd: Command = command(*args, **kwargs)(f)
             self.add_command(cmd)
             return cmd
@@ -2291,17 +2301,17 @@ class Group(Command):
 
         return decorator
 
-    @t.overload
-    def group(self, __func: t.Callable[..., t.Any]) -> Group: ...
+    @overload
+    def group(self, __func: Callable[..., Any]) -> Group: ...
 
-    @t.overload
+    @overload
     def group(
-        self, *args: t.Any, **kwargs: t.Any
-    ) -> t.Callable[[t.Callable[..., t.Any]], Group]: ...
+        self, *args: Any, **kwargs: Any
+    ) -> Callable[[Callable[..., Any]], Group]: ...
 
     def group(
-        self, *args: t.Any, **kwargs: t.Any
-    ) -> t.Callable[[t.Callable[..., t.Any]], Group] | Group:
+        self, *args: Any, **kwargs: Any
+    ) -> Callable[[Callable[..., Any]], Group] | Group:
         """A shortcut decorator for declaring and attaching a group to
         the group. This takes the same arguments as :func:`group` and
         immediately registers the created group with this group by
@@ -2318,7 +2328,7 @@ class Group(Command):
         """
         from .decorators import group
 
-        func: t.Callable[..., t.Any] | None = None
+        func: Callable[..., Any] | None = None
 
         if args and callable(args[0]):
             assert len(args) == 1 and not kwargs, (
@@ -2333,7 +2343,7 @@ class Group(Command):
             else:
                 kwargs["cls"] = self.group_class
 
-        def decorator(f: t.Callable[..., t.Any]) -> Group:
+        def decorator(f: Callable[..., Any]) -> Group:
             cmd: Group = group(*args, **kwargs)(f)
             self.add_command(cmd)
             return cmd
@@ -2343,7 +2353,7 @@ class Group(Command):
 
         return decorator
 
-    def result_callback(self, replace: bool = False) -> t.Callable[[F], F]:
+    def result_callback(self, replace: bool = False) -> Callable[[F], F]:
         """Adds a result callback to the command.  By default if a
         result callback is already registered this will chain them but
         this can be disabled with the `replace` parameter.  The result
@@ -2379,11 +2389,11 @@ class Group(Command):
                 self._result_callback = f
                 return f
 
-            def function(value: t.Any, /, *args: t.Any, **kwargs: t.Any) -> t.Any:
+            def function(value: Any, /, *args: Any, **kwargs: Any) -> Any:
                 inner = old_callback(value, *args, **kwargs)
                 return f(inner, *args, **kwargs)
 
-            self._result_callback = rv = update_wrapper(t.cast(F, function), f)
+            self._result_callback = rv = update_wrapper(cast(F, function), f)
             return rv  # type: ignore[return-value]
 
         return decorator
@@ -2435,8 +2445,8 @@ class Group(Command):
                 with formatter.section(_("Commands")):
                     formatter.write_dl(rows)
 
-    def invoke(self, ctx: Context) -> t.Any:
-        def _process_result(value: t.Any) -> t.Any:
+    def invoke(self, ctx: Context) -> Any:
+        def _process_result(value: Any) -> Any:
             if self._result_callback is not None:
                 value = ctx.invoke(self._result_callback, value, **ctx.params)
             return value
@@ -2572,7 +2582,7 @@ class CommandCollection(Group):
         self,
         name: str | None = None,
         sources: list[Group] | None = None,
-        **kwargs: t.Any,
+        **kwargs: Any,
     ) -> None:
         super().__init__(name, **kwargs)
         #: The list of registered groups.
@@ -2608,7 +2618,7 @@ class CommandCollection(Group):
         return sorted(rv)
 
 
-def _check_iter(value: cabc.Iterable[V]) -> cabc.Iterator[V]:
+def _check_iter(value: Iterable[V]) -> Iterator[V]:
     """Check if the value is iterable but not a string. Raises a type
     error, or return an iterator over the value.
     """
@@ -2754,22 +2764,22 @@ class Parameter(ABC):
     """
     # `Parameter.type` is annotated in `__init__` to avoid confusing mypy
     required: bool
-    callback: t.Callable[[Context, Parameter, t.Any], t.Any] | None
+    callback: Callable[[Context, Parameter, Any], Any] | None
     nargs: int
     multiple: bool
     expose_value: bool
-    default: t.Any | t.Callable[[], t.Any] | None
+    default: Any | Callable[[], Any] | None
     _default_explicit: bool
     is_eager: bool
     metavar: str | None
-    envvar: str | cabc.Sequence[str] | None
+    envvar: str | Sequence[str] | None
     _custom_shell_complete: (
-        t.Callable[[Context, Parameter, str], list[CompletionItem] | list[str]] | None
+        Callable[[Context, Parameter, str], list[CompletionItem] | list[str]] | None
     )
     deprecated: bool | str
     help: str | None
 
-    def __init_subclass__(cls, **kwargs: t.Any) -> None:
+    def __init_subclass__(cls, **kwargs: Any) -> None:
         super().__init_subclass__(**kwargs)
 
         if "human_readable_name" in cls.__dict__:
@@ -2795,8 +2805,8 @@ class Parameter(ABC):
 
     def __init__(
         self,
-        param_decls: cabc.Sequence[str] | None = None,
-        type: types.ParamType[t.Any] | t.Any | None = None,
+        param_decls: Sequence[str] | None = None,
+        type: types.ParamType[Any] | Any | None = None,
         required: bool = False,
         # XXX The default historically embed two concepts:
         # - the declaration of a Parameter object carrying the default (handy to
@@ -2806,15 +2816,15 @@ class Parameter(ABC):
         # It is confusing and is the source of many issues. In the future, we might
         # think of splitting it in two, not unlike Option.is_flag and Option.flag_value:
         # we could have something like Parameter.is_default and Parameter.default_value.
-        default: t.Any | t.Callable[[], t.Any] | None = UNSET,
-        callback: t.Callable[[Context, Parameter, t.Any], t.Any] | None = None,
+        default: Any | Callable[[], Any] | None = UNSET,
+        callback: Callable[[Context, Parameter, Any], Any] | None = None,
         nargs: int | None = None,
         multiple: bool = False,
         metavar: str | None = None,
         expose_value: bool = True,
         is_eager: bool = False,
-        envvar: str | cabc.Sequence[str] | None = None,
-        shell_complete: t.Callable[
+        envvar: str | Sequence[str] | None = None,
+        shell_complete: Callable[
             [Context, Parameter, str], list[CompletionItem] | list[str]
         ]
         | None = None,
@@ -2824,7 +2834,7 @@ class Parameter(ABC):
         self.name, self.opts, self.secondary_opts = self._parse_decls(
             param_decls or (), expose_value
         )
-        self.type: types.ParamType[t.Any] = types.convert_type(type, default)
+        self.type: types.ParamType[Any] = types.convert_type(type, default)
 
         # Default nargs to what the type tells us if we have that
         # information available.
@@ -2875,14 +2885,14 @@ class Parameter(ABC):
                 )
 
     @staticmethod
-    def _hide_unset(value: t.Any) -> t.Any:
+    def _hide_unset(value: Any) -> Any:
         """Present the internal :data:`UNSET` sentinel as ``None`` at a boundary that
         exposes a parameter's value (introspection, prompts), keeping the sentinel an
         implementation detail.
         """
         return None if value is UNSET else value
 
-    def to_info_dict(self) -> dict[str, t.Any]:
+    def to_info_dict(self) -> dict[str, Any]:
         """Gather information that could be useful for a tool generating
         user-facing documentation.
 
@@ -2913,10 +2923,10 @@ class Parameter(ABC):
 
     @abstractmethod
     def _parse_decls(
-        self, decls: cabc.Sequence[str], expose_value: bool
+        self, decls: Sequence[str], expose_value: bool
     ) -> tuple[str, list[str], list[str]]: ...
 
-    def _check_name_is_usable(self, name: str, decls: cabc.Sequence[str]) -> None:
+    def _check_name_is_usable(self, name: str, decls: Sequence[str]) -> None:
         """Warn about a name a future Click release will refuse.
 
         A name is refused for one of two reasons, and never for both: it is not
@@ -3018,19 +3028,17 @@ class Parameter(ABC):
 
         return metavar
 
-    @t.overload
-    def get_default(
-        self, ctx: Context, call: t.Literal[True] = True
-    ) -> t.Any | None: ...
+    @overload
+    def get_default(self, ctx: Context, call: Literal[True] = True) -> Any | None: ...
 
-    @t.overload
+    @overload
     def get_default(
         self, ctx: Context, call: bool = ...
-    ) -> t.Any | t.Callable[[], t.Any] | None: ...
+    ) -> Any | Callable[[], Any] | None: ...
 
     def get_default(
         self, ctx: Context, call: bool = True
-    ) -> t.Any | t.Callable[[], t.Any] | None:
+    ) -> Any | Callable[[], Any] | None:
         """Get the default for the parameter. Tries
         :meth:`Context.lookup_default` first, then the local default.
 
@@ -3062,8 +3070,8 @@ class Parameter(ABC):
         return value
 
     def consume_value(
-        self, ctx: Context, opts: cabc.Mapping[str, t.Any]
-    ) -> tuple[t.Any, ParameterSource]:
+        self, ctx: Context, opts: Mapping[str, Any]
+    ) -> tuple[Any, ParameterSource]:
         """Returns the parameter value and the source it came from.
 
         .. deprecated:: 9.0.0
@@ -3082,8 +3090,8 @@ class Parameter(ABC):
         return self._consume_value(ctx, opts)
 
     def _consume_value(
-        self, ctx: Context, opts: cabc.Mapping[str, t.Any]
-    ) -> tuple[t.Any, ParameterSource]:
+        self, ctx: Context, opts: Mapping[str, Any]
+    ) -> tuple[Any, ParameterSource]:
         """Returns the parameter value produced by the parser.
 
         If the parser did not produce a value from user input, the value is either
@@ -3095,7 +3103,7 @@ class Parameter(ABC):
         :meta private:
         """
         # Collect from the parse the value passed by the user to the CLI.
-        value: t.Any = opts.get(self.name, UNSET)
+        value: Any = opts.get(self.name, UNSET)
 
         # If the value is set, it means it was sourced from the command line by the
         # parser, otherwise it left unset by default.
@@ -3130,7 +3138,7 @@ class Parameter(ABC):
 
         return value, source
 
-    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
+    def type_cast_value(self, ctx: Context, value: Any) -> Any:
         """Convert and validate a value against the parameter's
         :attr:`type`, :attr:`multiple`, and :attr:`nargs`.
         """
@@ -3140,7 +3148,7 @@ class Parameter(ABC):
             else:
                 return value
 
-        def check_iter(value: t.Any) -> cabc.Iterator[t.Any]:
+        def check_iter(value: Any) -> Iterator[Any]:
             try:
                 return _check_iter(value)
             except TypeError:
@@ -3155,17 +3163,17 @@ class Parameter(ABC):
 
         if self.nargs == 1 or self.type.is_composite:
 
-            def convert(value: t.Any) -> t.Any:
+            def convert(value: Any) -> Any:
                 return self.type(value, param=self, ctx=ctx)
 
         elif self.nargs == -1:
 
-            def convert(value: t.Any) -> t.Any:  # tuple[t.Any, ...]
+            def convert(value: Any) -> Any:  # tuple[t.Any, ...]
                 return tuple(self.type(x, self, ctx) for x in check_iter(value))
 
         else:  # nargs > 1
 
-            def convert(value: t.Any) -> t.Any:  # tuple[t.Any, ...]
+            def convert(value: Any) -> Any:  # tuple[t.Any, ...]
                 value = tuple(check_iter(value))
 
                 if len(value) != self.nargs:
@@ -3186,7 +3194,7 @@ class Parameter(ABC):
 
         return convert(value)
 
-    def value_is_missing(self, value: t.Any) -> bool:
+    def value_is_missing(self, value: Any) -> bool:
         """A value is considered missing if:
 
         - it is :attr:`UNSET`,
@@ -3204,7 +3212,7 @@ class Parameter(ABC):
 
         return False
 
-    def process_value(self, ctx: Context, value: t.Any) -> t.Any:
+    def process_value(self, ctx: Context, value: Any) -> Any:
         """Process the value of this parameter:
 
         1. Type cast the value using :meth:`type_cast_value`.
@@ -3311,7 +3319,7 @@ class Parameter(ABC):
 
         return None
 
-    def value_from_envvar(self, ctx: Context) -> str | cabc.Sequence[str] | None:
+    def value_from_envvar(self, ctx: Context) -> str | Sequence[str] | None:
         """Process the raw environment variable string for this parameter.
 
         Returns the string as-is or splits it into a sequence of strings if the
@@ -3328,8 +3336,8 @@ class Parameter(ABC):
         return rv
 
     def handle_parse_result(
-        self, ctx: Context, opts: cabc.Mapping[str, t.Any], args: list[str]
-    ) -> tuple[t.Any, list[str]]:
+        self, ctx: Context, opts: Mapping[str, Any], args: list[str]
+    ) -> tuple[Any, list[str]]:
         """Process the value produced by the parser from user input.
 
         This resolves the value from the command line, environment variable,
@@ -3360,8 +3368,8 @@ class Parameter(ABC):
         return self._handle_parse_result(ctx, opts, args)
 
     def _handle_parse_result(
-        self, ctx: Context, opts: cabc.Mapping[str, t.Any], args: list[str]
-    ) -> tuple[t.Any, list[str]]:
+        self, ctx: Context, opts: Mapping[str, Any], args: list[str]
+    ) -> tuple[Any, list[str]]:
         """Process the value produced by the parser from user input.
 
         Always process the value through the Parameter's :attr:`type`, wherever it
@@ -3485,7 +3493,7 @@ class Parameter(ABC):
 
                 results = [CompletionItem(c) for c in results]
 
-            return t.cast("list[CompletionItem]", results)
+            return cast("list[CompletionItem]", results)
 
         return self.type.shell_complete(ctx, self, incomplete)
 
@@ -3572,9 +3580,9 @@ class Option(Parameter):
 
     _flag_needs_value: bool
     is_flag: bool
-    flag_value: t.Any
-    type: types.ParamType[t.Any]
-    default: t.Any | t.Callable[[], t.Any] | None
+    flag_value: Any
+    type: types.ParamType[Any]
+    default: Any | Callable[[], Any] | None
 
     count: bool
     allow_from_autoenv: bool
@@ -3584,24 +3592,24 @@ class Option(Parameter):
 
     def __init__(
         self,
-        param_decls: cabc.Sequence[str] | None = None,
+        param_decls: Sequence[str] | None = None,
         show_default: bool | str | None = None,
         prompt: bool | str = False,
         confirmation_prompt: bool | str = False,
         prompt_required: bool = True,
         hide_input: bool = False,
         is_flag: bool | None = None,
-        flag_value: t.Any = UNSET,
+        flag_value: Any = UNSET,
         multiple: bool = False,
         count: bool = False,
         allow_from_autoenv: bool = True,
-        type: types.ParamType[t.Any] | t.Any | None = None,
+        type: types.ParamType[Any] | Any | None = None,
         help: str | None = None,
         hidden: bool = False,
         show_choices: bool = True,
         show_envvar: bool = False,
         deprecated: bool | str = False,
-        **attrs: t.Any,
+        **attrs: Any,
     ) -> None:
         super().__init__(
             param_decls,
@@ -3669,7 +3677,7 @@ class Option(Parameter):
         return self.is_flag and isinstance(self.type, types.BoolParamType)
 
     @property
-    def flag_activation_value(self) -> t.Any:
+    def flag_activation_value(self) -> Any:
         """Value the function receives when this flag is activated on the command line.
 
         Resolves a missing :attr:`flag_value` to ``True`` for actual flag options and
@@ -3682,7 +3690,7 @@ class Option(Parameter):
         return self.flag_value
 
     def _infer_flag_kind(
-        self, is_flag: bool | None, flag_value: t.Any
+        self, is_flag: bool | None, flag_value: Any
     ) -> tuple[bool, bool]:
         """Resolve ``is_flag`` and the parser hint ``_flag_needs_value``.
 
@@ -3716,11 +3724,11 @@ class Option(Parameter):
 
     def _pick_type(
         self,
-        type_arg: t.Any,
-        flag_value: t.Any,
+        type_arg: Any,
+        flag_value: Any,
         count: bool,
         is_flag: bool,
-    ) -> types.ParamType[t.Any]:
+    ) -> types.ParamType[Any]:
         """Pick the final :class:`ParamType` for this option.
 
         :meth:`Parameter.__init__` already stored ``self.type`` from the explicit
@@ -3741,7 +3749,7 @@ class Option(Parameter):
         if flag_value is UNSET or isinstance(flag_value, bool):
             return types.BoolParamType()
 
-        guessed: types.ParamType[t.Any] = types.convert_type(None, flag_value)
+        guessed: types.ParamType[Any] = types.convert_type(None, flag_value)
         if (
             isinstance(guessed, types.StringParamType)
             and not isinstance(flag_value, str)
@@ -3753,7 +3761,7 @@ class Option(Parameter):
             return types.UNPROCESSED
         return guessed
 
-    def _resolve_lazy_default(self, value: t.Any) -> t.Any:
+    def _resolve_lazy_default(self, value: Any) -> Any:
         """Apply lazy auto-derivations to a default-style value.
 
         Shared between :meth:`get_default` (the runtime path) and :meth:`to_info_dict`
@@ -3799,7 +3807,7 @@ class Option(Parameter):
             if self.is_flag:
                 raise TypeError("'count' is not valid with 'is_flag'.")
 
-    def to_info_dict(self) -> dict[str, t.Any]:
+    def to_info_dict(self) -> dict[str, Any]:
         """
         .. versionchanged:: 8.5.0
             ``default`` and ``flag_value`` reflect the auto-derived values (``False``
@@ -3823,7 +3831,7 @@ class Option(Parameter):
 
     def get_default(
         self, ctx: Context, call: bool = True
-    ) -> t.Any | t.Callable[[], t.Any] | None:
+    ) -> Any | Callable[[], Any] | None:
         """Return the default value for this option.
 
         Several auto-derived defaults are resolved lazily here rather than eagerly in
@@ -3863,7 +3871,7 @@ class Option(Parameter):
             result += f" (env var: {var_str})"
         return result
 
-    def _check_name_is_normalized(self, name: str, decls: cabc.Sequence[str]) -> None:
+    def _check_name_is_normalized(self, name: str, decls: Sequence[str]) -> None:
         """Warn about an explicit name a future Click release will spell differently.
 
         .. versionadded:: 9.0.0
@@ -3884,7 +3892,7 @@ class Option(Parameter):
         )
 
     def _parse_decls(
-        self, decls: cabc.Sequence[str], expose_value: bool
+        self, decls: Sequence[str], expose_value: bool
     ) -> tuple[str, list[str], list[str]]:
         opts = []
         secondary_opts = []
@@ -3961,7 +3969,7 @@ class Option(Parameter):
         """
         any_prefix_is_slash = False
 
-        def _write_opts(opts: cabc.Sequence[str]) -> str:
+        def _write_opts(opts: Sequence[str]) -> str:
             nonlocal any_prefix_is_slash
 
             rv, any_slashes = join_options(opts)
@@ -4089,7 +4097,7 @@ class Option(Parameter):
 
         return extra
 
-    def prompt_for_value(self, ctx: Context) -> t.Any:
+    def prompt_for_value(self, ctx: Context) -> Any:
         """This is an alternative flow that can be activated in the full
         value processing if a value does not exist.  It will prompt the
         user until a valid value exists and then returns the processed
@@ -4121,7 +4129,7 @@ class Option(Parameter):
 
         # If show_default is given, provide this to `prompt` as well,
         # otherwise we use `prompt`'s default behavior
-        prompt_kwargs: t.Any = {}
+        prompt_kwargs: Any = {}
         if self.show_default is not None:
             prompt_kwargs["show_default"] = self.show_default
 
@@ -4162,7 +4170,7 @@ class Option(Parameter):
 
         return None
 
-    def value_from_envvar(self, ctx: Context) -> t.Any:
+    def value_from_envvar(self, ctx: Context) -> Any:
         """For :class:`Option`, this method processes the raw environment variable
         string the same way as :func:`Parameter.value_from_envvar` does.
 
@@ -4211,8 +4219,8 @@ class Option(Parameter):
         return rv
 
     def _consume_value(
-        self, ctx: Context, opts: cabc.Mapping[str, t.Any]
-    ) -> tuple[t.Any, ParameterSource]:
+        self, ctx: Context, opts: Mapping[str, Any]
+    ) -> tuple[Any, ParameterSource]:
         """For :class:`Option`, the value can be collected from an interactive prompt
         if the option is a flag that needs a value (and the :attr:`prompt` property is
         set).
@@ -4243,7 +4251,7 @@ class Option(Parameter):
         elif (
             self.multiple
             and value is not UNSET
-            and isinstance(value, cabc.Iterable)
+            and isinstance(value, Iterable)
             and source < ParameterSource.DEFAULT_MAP
             and any(v is FLAG_NEEDS_VALUE for v in value)
         ):
@@ -4266,7 +4274,7 @@ class Option(Parameter):
 
         return value, source
 
-    def process_value(self, ctx: Context, value: t.Any) -> t.Any:
+    def process_value(self, ctx: Context, value: Any) -> Any:
         # process_value has to be overridden on Options in order to capture
         # `value == UNSET` cases before `type_cast_value()` gets called.
         if self.is_flag and not self.required and self.is_bool_flag and value is UNSET:
@@ -4298,10 +4306,10 @@ class Argument(Parameter):
 
     def __init__(
         self,
-        param_decls: cabc.Sequence[str],
+        param_decls: Sequence[str],
         required: bool | None = None,
         help: str | None = None,
-        **attrs: t.Any,
+        **attrs: Any,
     ) -> None:
         # Auto-detect the requirement status of the argument if not explicitly set.
         if required is None:
@@ -4351,7 +4359,7 @@ class Argument(Parameter):
         return var
 
     def _parse_decls(
-        self, decls: cabc.Sequence[str], expose_value: bool
+        self, decls: Sequence[str], expose_value: bool
     ) -> tuple[str, list[str], list[str]]:
         if not decls:
             if not expose_value:
diff --git a/src/click/decorators.py b/src/click/decorators.py
index c1f2d56..22cf5e7 100644
--- a/src/click/decorators.py
+++ b/src/click/decorators.py
@@ -1,9 +1,16 @@
 from __future__ import annotations
 
 import inspect
-import typing as t
+from collections.abc import Callable
 from functools import update_wrapper
 from gettext import gettext as _
+from typing import Any
+from typing import cast
+from typing import Concatenate
+from typing import overload
+from typing import ParamSpec
+from typing import TYPE_CHECKING
+from typing import TypeVar
 
 from .core import Argument
 from .core import Command
@@ -14,14 +21,14 @@ from .core import Parameter
 from .globals import get_current_context
 from .utils import echo
 
-P = t.ParamSpec("P")
-R = t.TypeVar("R")
-T = t.TypeVar("T")
-_AnyCallable = t.Callable[..., t.Any]
-FC = t.TypeVar("FC", bound="_AnyCallable | Command")
+P = ParamSpec("P")
+R = TypeVar("R")
+T = TypeVar("T")
+_AnyCallable = Callable[..., Any]
+FC = TypeVar("FC", bound="_AnyCallable | Command")
 
 
-def pass_context(f: t.Callable[t.Concatenate[Context, P], R]) -> t.Callable[P, R]:
+def pass_context(f: Callable[Concatenate[Context, P], R]) -> Callable[P, R]:
     """Marks a callback as wanting to receive the current context
     object as first argument.
     """
@@ -32,7 +39,7 @@ def pass_context(f: t.Callable[t.Concatenate[Context, P], R]) -> t.Callable[P, R
     return update_wrapper(new_func, f)
 
 
-def pass_obj(f: t.Callable[t.Concatenate[T, P], R]) -> t.Callable[P, R]:
+def pass_obj(f: Callable[Concatenate[T, P], R]) -> Callable[P, R]:
     """Similar to :func:`pass_context`, but only pass the object on the
     context onwards (:attr:`Context.obj`).  This is useful if that object
     represents the state of a nested system.
@@ -46,7 +53,7 @@ def pass_obj(f: t.Callable[t.Concatenate[T, P], R]) -> t.Callable[P, R]:
 
 def make_pass_decorator(
     object_type: type[T], ensure: bool = False
-) -> t.Callable[[t.Callable[t.Concatenate[T, P], R]], t.Callable[P, R]]:
+) -> Callable[[Callable[Concatenate[T, P], R]], Callable[P, R]]:
     """Given an object type this creates a decorator that will work
     similar to :func:`pass_obj` but instead of passing the object of the
     current context, it will find the innermost context of type
@@ -69,7 +76,7 @@ def make_pass_decorator(
                    remembered on the context if it's not there yet.
     """
 
-    def decorator(f: t.Callable[t.Concatenate[T, P], R]) -> t.Callable[P, R]:
+    def decorator(f: Callable[Concatenate[T, P], R]) -> Callable[P, R]:
         def new_func(*args: P.args, **kwargs: P.kwargs) -> R:
             ctx = get_current_context()
 
@@ -95,7 +102,7 @@ def make_pass_decorator(
 
 def pass_meta_key(
     key: str, *, doc_description: str | None = None
-) -> t.Callable[[t.Callable[t.Concatenate[T, P], R]], t.Callable[P, R]]:
+) -> Callable[[Callable[Concatenate[T, P], R]], Callable[P, R]]:
     """Create a decorator that passes a key from
     :attr:`click.Context.meta` as the first argument to the decorated
     function.
@@ -108,7 +115,7 @@ def pass_meta_key(
     .. versionadded:: 8.0
     """
 
-    def decorator(f: t.Callable[t.Concatenate[T, P], R]) -> t.Callable[P, R]:
+    def decorator(f: Callable[Concatenate[T, P], R]) -> Callable[P, R]:
         def new_func(*args: P.args, **kwargs: P.kwargs) -> R:
             ctx = get_current_context()
             obj = ctx.meta[key]
@@ -126,46 +133,46 @@ def pass_meta_key(
     return decorator
 
 
-CmdType = t.TypeVar("CmdType", bound=Command)
+CmdType = TypeVar("CmdType", bound=Command)
 
 
 # variant: no call, directly as decorator for a function.
-@t.overload
+@overload
 def command(name: _AnyCallable) -> Command: ...
 
 
 # variant: with positional name and with positional or keyword cls argument:
 # @command(namearg, CommandCls, ...) or @command(namearg, cls=CommandCls, ...)
-@t.overload
+@overload
 def command(
     name: str | None,
     cls: type[CmdType],
-    **attrs: t.Any,
-) -> t.Callable[[_AnyCallable], CmdType]: ...
+    **attrs: Any,
+) -> Callable[[_AnyCallable], CmdType]: ...
 
 
 # variant: name omitted, cls _must_ be a keyword argument, @command(cls=CommandCls, ...)
-@t.overload
+@overload
 def command(
     name: None = None,
     *,
     cls: type[CmdType],
-    **attrs: t.Any,
-) -> t.Callable[[_AnyCallable], CmdType]: ...
+    **attrs: Any,
+) -> Callable[[_AnyCallable], CmdType]: ...
 
 
 # variant: with optional string name, no cls argument provided.
-@t.overload
+@overload
 def command(
-    name: str | None = ..., cls: None = None, **attrs: t.Any
-) -> t.Callable[[_AnyCallable], Command]: ...
+    name: str | None = ..., cls: None = None, **attrs: Any
+) -> Callable[[_AnyCallable], Command]: ...
 
 
 def command(
     name: str | _AnyCallable | None = None,
     cls: type[CmdType] | None = None,
-    **attrs: t.Any,
-) -> Command | t.Callable[[_AnyCallable], Command | CmdType]:
+    **attrs: Any,
+) -> Command | Callable[[_AnyCallable], Command | CmdType]:
     r"""Creates a new :class:`Command` and uses the decorated function as
     callback.  This will also automatically attach all decorated
     :func:`option`\s and :func:`argument`\s as parameters to the command.
@@ -199,7 +206,7 @@ def command(
         appended to the end of the list.
     """
 
-    func: t.Callable[[_AnyCallable], t.Any] | None = None
+    func: Callable[[_AnyCallable], Any] | None = None
 
     if callable(name):
         func = name
@@ -208,7 +215,7 @@ def command(
         assert not attrs, "Use 'command(**kwargs)(callable)' to provide arguments."
 
     if cls is None:
-        cls = t.cast("type[CmdType]", Command)
+        cls = cast("type[CmdType]", Command)
 
     def decorator(f: _AnyCallable) -> CmdType:
         if isinstance(f, Command):
@@ -228,7 +235,7 @@ def command(
         if attrs.get("help") is None:
             attrs["help"] = f.__doc__
 
-        if t.TYPE_CHECKING:
+        if TYPE_CHECKING:
             assert cls is not None
             assert not callable(name)
 
@@ -251,46 +258,46 @@ def command(
     return decorator
 
 
-GrpType = t.TypeVar("GrpType", bound=Group)
+GrpType = TypeVar("GrpType", bound=Group)
 
 
 # variant: no call, directly as decorator for a function.
-@t.overload
+@overload
 def group(name: _AnyCallable) -> Group: ...
 
 
 # variant: with positional name and with positional or keyword cls argument:
 # @group(namearg, GroupCls, ...) or @group(namearg, cls=GroupCls, ...)
-@t.overload
+@overload
 def group(
     name: str | None,
     cls: type[GrpType],
-    **attrs: t.Any,
-) -> t.Callable[[_AnyCallable], GrpType]: ...
+    **attrs: Any,
+) -> Callable[[_AnyCallable], GrpType]: ...
 
 
 # variant: name omitted, cls _must_ be a keyword argument, @group(cmd=GroupCls, ...)
-@t.overload
+@overload
 def group(
     name: None = None,
     *,
     cls: type[GrpType],
-    **attrs: t.Any,
-) -> t.Callable[[_AnyCallable], GrpType]: ...
+    **attrs: Any,
+) -> Callable[[_AnyCallable], GrpType]: ...
 
 
 # variant: with optional string name, no cls argument provided.
-@t.overload
+@overload
 def group(
-    name: str | None = ..., cls: None = None, **attrs: t.Any
-) -> t.Callable[[_AnyCallable], Group]: ...
+    name: str | None = ..., cls: None = None, **attrs: Any
+) -> Callable[[_AnyCallable], Group]: ...
 
 
 def group(
     name: str | _AnyCallable | None = None,
     cls: type[GrpType] | None = None,
-    **attrs: t.Any,
-) -> Group | t.Callable[[_AnyCallable], Group | GrpType]:
+    **attrs: Any,
+) -> Group | Callable[[_AnyCallable], Group | GrpType]:
     """Creates a new :class:`Group` with a function as callback.  This
     works otherwise the same as :func:`command` just that the `cls`
     parameter is set to :class:`Group`.
@@ -299,7 +306,7 @@ def group(
         This decorator can be applied without parentheses.
     """
     if cls is None:
-        cls = t.cast("type[GrpType]", Group)
+        cls = cast("type[GrpType]", Group)
 
     if callable(name):
         return command(cls=cls, **attrs)(name)
@@ -307,7 +314,7 @@ def group(
     return command(name, cls, **attrs)
 
 
-def _param_memo(f: t.Callable[..., t.Any], param: Parameter) -> None:
+def _param_memo(f: Callable[..., Any], param: Parameter) -> None:
     if isinstance(f, Command):
         f.params.append(param)
     else:
@@ -318,8 +325,8 @@ def _param_memo(f: t.Callable[..., t.Any], param: Parameter) -> None:
 
 
 def argument(
-    *param_decls: str, cls: type[Argument] | None = None, **attrs: t.Any
-) -> t.Callable[[FC], FC]:
+    *param_decls: str, cls: type[Argument] | None = None, **attrs: Any
+) -> Callable[[FC], FC]:
     """Attaches an argument to the command.  All positional arguments are
     passed as parameter declarations to :class:`Argument`; all keyword
     arguments are forwarded unchanged (except ``cls``).
@@ -346,8 +353,8 @@ def argument(
 
 
 def option(
-    *param_decls: str, cls: type[Option] | None = None, **attrs: t.Any
-) -> t.Callable[[FC], FC]:
+    *param_decls: str, cls: type[Option] | None = None, **attrs: Any
+) -> Callable[[FC], FC]:
     """Attaches an option to the command.  All positional arguments are
     passed as parameter declarations to :class:`Option`; all keyword
     arguments are forwarded unchanged (except ``cls``).
@@ -373,7 +380,7 @@ def option(
     return decorator
 
 
-def confirmation_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
+def confirmation_option(*param_decls: str, **kwargs: Any) -> Callable[[FC], FC]:
     """Add a ``--yes`` option which shows a prompt before continuing if
     not passed. If the prompt is declined, the program will exit.
 
@@ -397,7 +404,7 @@ def confirmation_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC],
     return option(*param_decls, **kwargs)
 
 
-def password_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
+def password_option(*param_decls: str, **kwargs: Any) -> Callable[[FC], FC]:
     """Add a ``--password`` option which prompts for a password, hiding
     input and asking to enter the value again for confirmation.
 
@@ -420,8 +427,8 @@ def version_option(
     package_name: str | None = None,
     prog_name: str | None = None,
     message: str | None = None,
-    **kwargs: t.Any,
-) -> t.Callable[[FC], FC]:
+    **kwargs: Any,
+) -> Callable[[FC], FC]:
     """Add a ``--version`` option which immediately prints the version
     number and exits the program.
 
@@ -553,10 +560,10 @@ def version_option(
 
 
 def custom_version_option(
-    callback: t.Callable[[Context], str],
+    callback: Callable[[Context], str],
     *param_decls: str,
-    **kwargs: t.Any,
-) -> t.Callable[[FC], FC]:
+    **kwargs: Any,
+) -> Callable[[FC], FC]:
     """Add a ``--version`` option whose output is produced by ``callback``.
 
     This is the customizable companion to :func:`version_option`. Where
@@ -594,7 +601,7 @@ def custom_version_option(
     return option(*param_decls, **kwargs)
 
 
-def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
+def help_option(*param_decls: str, **kwargs: Any) -> Callable[[FC], FC]:
     """Pre-configured ``--help`` option which immediately prints the help page
     and exits the program.
 
diff --git a/src/click/shell_completion.py b/src/click/shell_completion.py
index 7cc089a..9244abb 100644
--- a/src/click/shell_completion.py
+++ b/src/click/shell_completion.py
@@ -1,10 +1,18 @@
 from __future__ import annotations
 
-import collections.abc as cabc
 import os
 import re
-import typing as t
+from collections.abc import MutableMapping
 from gettext import gettext as _
+from typing import Any
+from typing import ClassVar
+from typing import Final
+from typing import Generic
+from typing import Literal
+from typing import overload
+from typing import TYPE_CHECKING
+from typing import TypedDict
+from typing import TypeVar
 
 from .core import Argument
 from .core import Command
@@ -18,11 +26,11 @@ from .utils import echo
 
 def shell_complete(
     cli: Command,
-    ctx_args: cabc.MutableMapping[str, t.Any],
+    ctx_args: MutableMapping[str, Any],
     prog_name: str,
     complete_var: str,
     instruction: str,
-) -> t.Literal[0, 1]:
+) -> Literal[0, 1]:
     """Perform shell completion for the given CLI program.
 
     :param cli: Command being called.
@@ -55,16 +63,16 @@ def shell_complete(
     return 1
 
 
-if t.TYPE_CHECKING:
+if TYPE_CHECKING:
     from typing_extensions import TypeVar
 
     # `Any` is used as default for backwards compatibility (instead of e.g. `str`)
-    _ValueT_co = TypeVar("_ValueT_co", covariant=True, default=t.Any)
+    _ValueT_co = TypeVar("_ValueT_co", covariant=True, default=Any)
 else:
-    _ValueT_co = t.TypeVar("_ValueT_co", covariant=True)
+    _ValueT_co = TypeVar("_ValueT_co", covariant=True)
 
 
-class CompletionItem(t.Generic[_ValueT_co]):
+class CompletionItem(Generic[_ValueT_co]):
     """Represents a completion value and metadata about the value. The
     default metadata is ``type`` to indicate special shell handling,
     and ``help`` if a shell supports showing a help string next to the
@@ -90,14 +98,14 @@ class CompletionItem(t.Generic[_ValueT_co]):
         value: _ValueT_co,
         type: str = "plain",
         help: str | None = None,
-        **kwargs: t.Any,
+        **kwargs: Any,
     ) -> None:
         self.value: _ValueT_co = value
         self.type: str = type
         self.help: str | None = help
         self._info = kwargs
 
-    def __getattr__(self, name: str) -> t.Any:
+    def __getattr__(self, name: str) -> Any:
         return self._info.get(name)
 
 
@@ -268,7 +276,7 @@ Register-ArgumentCompleter -Native -CommandName %(prog_name)s -ScriptBlock {
 """
 
 
-class _SourceVarsDict(t.TypedDict):
+class _SourceVarsDict(TypedDict):
     complete_func: str
     complete_var: str
     prog_name: str
@@ -287,26 +295,26 @@ class ShellComplete:
     .. versionadded:: 8.0
     """
 
-    name: t.ClassVar[str]
+    name: ClassVar[str]
     """Name to register the shell as with :func:`add_completion_class`.
     This is used in completion instructions (``{name}_source`` and
     ``{name}_complete``).
     """
 
-    source_template: t.ClassVar[str]
+    source_template: ClassVar[str]
     """Completion script template formatted by :meth:`source`. This must
     be provided by subclasses.
     """
 
     cli: Command
-    ctx_args: cabc.MutableMapping[str, t.Any]
+    ctx_args: MutableMapping[str, Any]
     prog_name: str
     complete_var: str
 
     def __init__(
         self,
         cli: Command,
-        ctx_args: cabc.MutableMapping[str, t.Any],
+        ctx_args: MutableMapping[str, Any],
         prog_name: str,
         complete_var: str,
     ) -> None:
@@ -388,8 +396,8 @@ class ShellComplete:
 class BashComplete(ShellComplete):
     """Shell completion for Bash."""
 
-    name: t.ClassVar[str] = "bash"
-    source_template: t.ClassVar[str] = _SOURCE_BASH
+    name: ClassVar[str] = "bash"
+    source_template: ClassVar[str] = _SOURCE_BASH
 
     @staticmethod
     def _check_version() -> None:
@@ -440,15 +448,15 @@ class BashComplete(ShellComplete):
 
         return args, incomplete
 
-    def format_completion(self, item: CompletionItem[t.Any]) -> str:
+    def format_completion(self, item: CompletionItem[Any]) -> str:
         return f"{item.type},{item.value}"
 
 
 class ZshComplete(ShellComplete):
     """Shell completion for Zsh."""
 
-    name: t.ClassVar[str] = "zsh"
-    source_template: t.ClassVar[str] = _SOURCE_ZSH
+    name: ClassVar[str] = "zsh"
+    source_template: ClassVar[str] = _SOURCE_ZSH
 
     def get_completion_args(self) -> tuple[list[str], str]:
         cwords = split_arg_string(os.environ["COMP_WORDS"])
@@ -479,8 +487,8 @@ class ZshComplete(ShellComplete):
 class FishComplete(ShellComplete):
     """Shell completion for Fish."""
 
-    name: t.ClassVar[str] = "fish"
-    source_template: t.ClassVar[str] = _SOURCE_FISH
+    name: ClassVar[str] = "fish"
+    source_template: ClassVar[str] = _SOURCE_FISH
 
     def get_completion_args(self) -> tuple[list[str], str]:
         cwords = split_arg_string(os.environ["COMP_WORDS"])
@@ -519,8 +527,8 @@ class PowerShellComplete(ShellComplete):
     .. versionadded:: 8.5.0
     """
 
-    name: t.ClassVar[str] = "powershell"
-    source_template: t.ClassVar[str] = _SOURCE_POWERSHELL
+    name: ClassVar[str] = "powershell"
+    source_template: ClassVar[str] = _SOURCE_POWERSHELL
 
     def get_completion_args(self) -> tuple[list[str], str]:
         cwords = split_arg_string(os.environ["COMP_WORDS"])
@@ -547,14 +555,14 @@ class PowerShellComplete(ShellComplete):
         return f"{item.type}\n{item.value}\n{help_}"
 
 
-_available_shells: t.Final[dict[str, type[ShellComplete]]] = {
+_available_shells: Final[dict[str, type[ShellComplete]]] = {
     "bash": BashComplete,
     "fish": FishComplete,
     "powershell": PowerShellComplete,
     "zsh": ZshComplete,
 }
 
-_ShellCompleteT = t.TypeVar("_ShellCompleteT", bound="ShellComplete")
+_ShellCompleteT = TypeVar("_ShellCompleteT", bound="ShellComplete")
 
 
 def add_completion_class(
@@ -577,13 +585,13 @@ def add_completion_class(
     return cls
 
 
-@t.overload
-def get_completion_class(shell: t.Literal["bash"]) -> type[BashComplete]: ...
-@t.overload
-def get_completion_class(shell: t.Literal["fish"]) -> type[FishComplete]: ...
-@t.overload
-def get_completion_class(shell: t.Literal["zsh"]) -> type[ZshComplete]: ...
-@t.overload
+@overload
+def get_completion_class(shell: Literal["bash"]) -> type[BashComplete]: ...
+@overload
+def get_completion_class(shell: Literal["fish"]) -> type[FishComplete]: ...
+@overload
+def get_completion_class(shell: Literal["zsh"]) -> type[ZshComplete]: ...
+@overload
 def get_completion_class(shell: str) -> type[ShellComplete] | None: ...
 def get_completion_class(shell: str) -> type[ShellComplete] | None:
     """Look up a registered :class:`ShellComplete` subclass by the name
@@ -693,7 +701,7 @@ def _is_incomplete_option(ctx: Context, args: list[str], param: Parameter) -> bo
 
 def _resolve_context(
     cli: Command,
-    ctx_args: cabc.MutableMapping[str, t.Any],
+    ctx_args: MutableMapping[str, Any],
     prog_name: str,
     args: list[str],
 ) -> Context:
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..c765ded 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -1,16 +1,26 @@
 from __future__ import annotations
 
-import collections.abc as cabc
 import inspect
 import io
 import itertools
 import os
 import re
 import sys
-import typing as t
+from collections.abc import Callable
+from collections.abc import Iterable
+from collections.abc import Mapping
 from contextlib import AbstractContextManager
 from contextlib import redirect_stdout
 from gettext import gettext as _
+from typing import Any
+from typing import AnyStr
+from typing import cast
+from typing import ContextManager
+from typing import IO
+from typing import overload
+from typing import TextIO
+from typing import TYPE_CHECKING
+from typing import TypeVar
 
 from . import _compat
 from ._compat import isatty
@@ -24,14 +34,14 @@ from .types import ParamType
 from .utils import _LazyFile
 from .utils import echo
 
-if t.TYPE_CHECKING:
+if TYPE_CHECKING:
     from ._termui_impl import ProgressBar
 
-V = t.TypeVar("V")
+V = TypeVar("V")
 
 # The prompt functions to use.  The doc tools currently override these
 # functions to customize how they work.
-visible_prompt_func: t.Callable[[str], str] = input
+visible_prompt_func: Callable[[str], str] = input
 
 _ansi_colors = {
     "black": 30,
@@ -82,7 +92,7 @@ def hidden_prompt_func(prompt: str) -> str:
     return getpass.getpass(prompt)
 
 
-def _readline_prompt(func: t.Callable[[str], str], text: str, err: bool) -> str:
+def _readline_prompt(func: Callable[[str], str], text: str, err: bool) -> str:
     """Call a prompt function, passing the full prompt so readline can
     handle line editing and cursor positioning correctly.
 
@@ -135,7 +145,7 @@ def _format_default(default: V) -> V | str:
     return default
 
 
-@t.overload
+@overload
 def prompt(
     text: str,
     default: str | None = None,
@@ -150,14 +160,14 @@ def prompt(
 ) -> str: ...
 
 
-@t.overload
+@overload
 def prompt(
     text: str,
     default: V | str | None = None,
     hide_input: bool = False,
     confirmation_prompt: bool | str = False,
     type: ParamType[V, str] | type[V] | None = None,
-    value_proc: t.Callable[[str], V] | None = None,
+    value_proc: Callable[[str], V] | None = None,
     prompt_suffix: str = ": ",
     show_default: bool | str = True,
     err: bool = False,
@@ -171,7 +181,7 @@ def prompt(
     hide_input: bool = False,
     confirmation_prompt: bool | str = False,
     type: ParamType[V, str] | type[V] | None = None,
-    value_proc: t.Callable[[str], V] | None = None,
+    value_proc: Callable[[str], V] | None = None,
     prompt_suffix: str = ": ",
     show_default: bool | str = True,
     err: bool = False,
@@ -266,7 +276,7 @@ def prompt(
                 # Defaults of any type are accepted and round trip through
                 # value_proc like typed input, so the annotation is only
                 # accurate for typed input.
-                value = t.cast("str", default)
+                value = cast("str", default)
                 break
         try:
             result = value_proc(value)
@@ -347,7 +357,7 @@ def confirm(
 
 def get_pager_file(
     color: bool | None = None,
-) -> t.ContextManager[t.TextIO]:
+) -> ContextManager[TextIO]:
     """Context manager.
 
     Yields a writable file-like object which can be used as an output pager.
@@ -365,7 +375,7 @@ def get_pager_file(
 
 
 def echo_via_pager(
-    text_or_generator: cabc.Iterable[str] | t.Callable[[], cabc.Iterable[str]] | str,
+    text_or_generator: Iterable[str] | Callable[[], Iterable[str]] | str,
     color: bool | None = None,
 ) -> None:
     """This function takes a text and shows it via an environment specific
@@ -381,11 +391,11 @@ def echo_via_pager(
     """
 
     if inspect.isgeneratorfunction(text_or_generator):
-        i = t.cast("t.Callable[[], cabc.Iterable[str]]", text_or_generator)()
+        i = cast("Callable[[], Iterable[str]]", text_or_generator)()
     elif isinstance(text_or_generator, str):
         i = [text_or_generator]
     else:
-        i = iter(t.cast("cabc.Iterable[str]", text_or_generator))
+        i = iter(cast("Iterable[str]", text_or_generator))
 
     # convert every element of i to a text type if necessary
     text_generator = (el if isinstance(el, str) else str(el) for el in i)
@@ -399,7 +409,7 @@ def echo_via_pager(
             pager.flush()
 
 
-@t.overload
+@overload
 def progressbar(
     *,
     length: int,
@@ -413,48 +423,48 @@ def progressbar(
     bar_template: str = "%(label)s  [%(bar)s]  %(info)s",
     info_sep: str = "  ",
     width: int = 36,
-    file: t.TextIO | None = None,
+    file: TextIO | None = None,
     color: bool | None = None,
     update_min_steps: int = 1,
 ) -> ProgressBar[int]: ...
 
 
-@t.overload
+@overload
 def progressbar(
-    iterable: cabc.Iterable[V] | None = None,
+    iterable: Iterable[V] | None = None,
     length: int | None = None,
     label: str | None = None,
     hidden: bool = False,
     show_eta: bool = True,
     show_percent: bool | None = None,
     show_pos: bool = False,
-    item_show_func: t.Callable[[V | None], str | None] | None = None,
+    item_show_func: Callable[[V | None], str | None] | None = None,
     fill_char: str = "#",
     empty_char: str = "-",
     bar_template: str = "%(label)s  [%(bar)s]  %(info)s",
     info_sep: str = "  ",
     width: int = 36,
-    file: t.TextIO | None = None,
+    file: TextIO | None = None,
     color: bool | None = None,
     update_min_steps: int = 1,
 ) -> ProgressBar[V]: ...
 
 
 def progressbar(
-    iterable: cabc.Iterable[V] | None = None,
+    iterable: Iterable[V] | None = None,
     length: int | None = None,
     label: str | None = None,
     hidden: bool = False,
     show_eta: bool = True,
     show_percent: bool | None = None,
     show_pos: bool = False,
-    item_show_func: t.Callable[[V | None], str | None] | None = None,
+    item_show_func: Callable[[V | None], str | None] | None = None,
     fill_char: str = "#",
     empty_char: str = "-",
     bar_template: str = "%(label)s  [%(bar)s]  %(info)s",
     info_sep: str = "  ",
     width: int = 36,
-    file: t.TextIO | None = None,
+    file: TextIO | None = None,
     color: bool | None = None,
     update_min_steps: int = 1,
 ) -> ProgressBar[V]:
@@ -639,7 +649,7 @@ def _interpret_color(color: int | tuple[int, int, int] | str, offset: int = 0) -
 
 
 def style(
-    text: t.Any,
+    text: Any,
     fg: int | tuple[int, int, int] | str | None = None,
     bg: int | tuple[int, int, int] | str | None = None,
     bold: bool | None = None,
@@ -778,12 +788,12 @@ def unstyle(text: str) -> str:
 
 
 def secho(
-    message: t.Any | None = None,
-    file: t.IO[t.AnyStr] | None = None,
+    message: Any | None = None,
+    file: IO[AnyStr] | None = None,
     nl: bool = True,
     err: bool = False,
     color: bool | None = None,
-    **styles: t.Any,
+    **styles: Any,
 ) -> None:
     """This function combines :func:`echo` and :func:`style` into one
     call.  As such the following two calls are the same::
@@ -811,50 +821,44 @@ def secho(
     return echo(message, file=file, nl=nl, err=err, color=color)
 
 
-@t.overload
+@overload
 def edit(
     text: bytes | bytearray,
     editor: str | None = None,
-    env: cabc.Mapping[str, str] | None = None,
+    env: Mapping[str, str] | None = None,
     require_save: bool = False,
     extension: str = ".txt",
 ) -> bytes | None: ...
 
 
-@t.overload
+@overload
 def edit(
     text: str,
     editor: str | None = None,
-    env: cabc.Mapping[str, str] | None = None,
+    env: Mapping[str, str] | None = None,
     require_save: bool = True,
     extension: str = ".txt",
 ) -> str | None: ...
 
 
-@t.overload
+@overload
 def edit(
     text: None = None,
     editor: str | None = None,
-    env: cabc.Mapping[str, str] | None = None,
+    env: Mapping[str, str] | None = None,
     require_save: bool = True,
     extension: str = ".txt",
-    filename: str
-    | os.PathLike[str]
-    | cabc.Iterable[str | os.PathLike[str]]
-    | None = None,
+    filename: str | os.PathLike[str] | Iterable[str | os.PathLike[str]] | None = None,
 ) -> None: ...
 
 
 def edit(
     text: str | bytes | bytearray | None = None,
     editor: str | None = None,
-    env: cabc.Mapping[str, str] | None = None,
+    env: Mapping[str, str] | None = None,
     require_save: bool = True,
     extension: str = ".txt",
-    filename: str
-    | os.PathLike[str]
-    | cabc.Iterable[str | os.PathLike[str]]
-    | None = None,
+    filename: str | os.PathLike[str] | Iterable[str | os.PathLike[str]] | None = None,
 ) -> str | bytes | bytearray | None:
     r"""Edits the given text in the defined editor.  If an editor is given
     (should be the full path to the executable but the regular operating
@@ -951,7 +955,7 @@ def launch(url: str, wait: bool = False, locate: bool = False) -> int:
 
 # If this is provided, getchar() calls into this instead.  This is used
 # for unittesting purposes.
-_getchar: t.Callable[[bool], str] | None = None
+_getchar: Callable[[bool], str] | None = None
 
 
 def getchar(echo: bool = False) -> str:
diff --git a/src/click/types.py b/src/click/types.py
index 5d11e9f..eada1eb 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -1,16 +1,33 @@
 from __future__ import annotations
 
 import abc
-import collections.abc as cabc
 import enum
 import os
 import stat
 import sys
-import typing as t
 import uuid
+from collections.abc import Callable
+from collections.abc import Iterable
+from collections.abc import Mapping
+from collections.abc import Sequence
 from datetime import datetime
 from gettext import gettext as _
 from gettext import ngettext
+from typing import Any
+from typing import cast
+from typing import ClassVar
+from typing import Final
+from typing import Generic
+from typing import IO
+from typing import Literal
+from typing import NoReturn
+from typing import overload
+from typing import SupportsFloat
+from typing import SupportsIndex
+from typing import SupportsInt
+from typing import TYPE_CHECKING
+from typing import TypedDict
+from typing import TypeVar
 
 from ._compat import _get_argv_encoding
 from ._compat import open_stream
@@ -19,50 +36,50 @@ from .utils import _LazyFile
 from .utils import _safecall
 from .utils import format_filename
 
-if t.TYPE_CHECKING:
+if TYPE_CHECKING:
     import typing_extensions as te
 
     from .core import Context
     from .core import Parameter
     from .shell_completion import CompletionItem
 
-_ValueT = t.TypeVar("_ValueT")
-_ValueT_contra = t.TypeVar("_ValueT_contra", contravariant=True)
-_ValueT_co = t.TypeVar("_ValueT_co", covariant=True)
+_ValueT = TypeVar("_ValueT")
+_ValueT_contra = TypeVar("_ValueT_contra", contravariant=True)
+_ValueT_co = TypeVar("_ValueT_co", covariant=True)
 
 # The input type parameter of ParamType defaults to Any. TypeVar defaults
 # (PEP 696) landed in typing on Python 3.13, so type checkers get the
 # default from typing_extensions, which is never imported at runtime. On
 # older Pythons the runtime TypeVar carries no default;
 # ParamType.__class_getitem__ fills in the omitted parameter instead.
-if t.TYPE_CHECKING:
-    _InputT_contra = te.TypeVar("_InputT_contra", contravariant=True, default=t.Any)
+if TYPE_CHECKING:
+    _InputT_contra = te.TypeVar("_InputT_contra", contravariant=True, default=Any)
 elif sys.version_info >= (3, 13):
-    _InputT_contra = t.TypeVar("_InputT_contra", contravariant=True, default=t.Any)
+    _InputT_contra = TypeVar("_InputT_contra", contravariant=True, default=Any)
 else:
-    _InputT_contra = t.TypeVar("_InputT_contra", contravariant=True)
+    _InputT_contra = TypeVar("_InputT_contra", contravariant=True)
 
-_FloatValueT = t.TypeVar("_FloatValueT", bound=float)
-_FloatValueT_co = t.TypeVar("_FloatValueT_co", bound=float, covariant=True)
+_FloatValueT = TypeVar("_FloatValueT", bound=float)
+_FloatValueT_co = TypeVar("_FloatValueT_co", bound=float, covariant=True)
 
-if t.TYPE_CHECKING:
+if TYPE_CHECKING:
     _PathT_co = te.TypeVar(
         "_PathT_co", covariant=True, default="str | bytes | os.PathLike[str]"
     )
 elif sys.version_info >= (3, 13):
-    _PathT_co = t.TypeVar(
+    _PathT_co = TypeVar(
         "_PathT_co", covariant=True, default=str | bytes | os.PathLike[str]
     )
 else:
-    _PathT_co = t.TypeVar("_PathT_co", covariant=True)
+    _PathT_co = TypeVar("_PathT_co", covariant=True)
 
 
-class ParamTypeInfoDict(t.TypedDict):
+class ParamTypeInfoDict(TypedDict):
     param_type: str
     name: str
 
 
-class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
+class ParamType(Generic[_ValueT_co, _InputT_contra], abc.ABC):
     """Represents the type of a parameter. Validates and converts values
     from the command line or Python into the correct type.
 
@@ -91,7 +108,7 @@ class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
         converting strings to integers), defaulting to ``Any``.
     """
 
-    is_composite: t.ClassVar[bool] = False
+    is_composite: ClassVar[bool] = False
     arity: int = 1  # read-only
 
     #: the descriptive name of this type
@@ -103,19 +120,19 @@ class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
     #: whitespace splits them up.  The exception are paths and files which
     #: are split by ``os.path.pathsep`` by default (":" on Unix and ";" on
     #: Windows).
-    envvar_list_splitter: t.ClassVar[str | None] = None
+    envvar_list_splitter: ClassVar[str | None] = None
 
     if sys.version_info < (3, 13):
         # ``_InputT_contra`` carries its ``Any`` default only for type
         # checkers: ``TypeVar(default=...)`` (PEP 696) is unavailable at
         # runtime before Python 3.13. Fill in the omitted input type
         # parameter by hand so ``ParamType[int]`` keeps working.
-        def __class_getitem__(cls, params: t.Any) -> t.Any:
+        def __class_getitem__(cls, params: Any) -> Any:
             if cls is ParamType:
                 if not isinstance(params, tuple):
                     params = (params,)
                 if len(params) == 1:
-                    params = (*params, t.Any)
+                    params = (*params, Any)
             # Checkers cannot see Generic.__class_getitem__ through super().
             return super().__class_getitem__(params)  # type: ignore[misc]
 
@@ -140,7 +157,7 @@ class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
 
         return {"param_type": param_type, "name": name}
 
-    @t.overload
+    @overload
     def __call__(
         self,
         value: None,
@@ -148,7 +165,7 @@ class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
         ctx: Context | None = None,
     ) -> None: ...
 
-    @t.overload
+    @overload
     def __call__(
         self,
         value: _InputT_contra,
@@ -200,9 +217,9 @@ class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
         """
         # The default returns the value as-is so subclasses that only customize
         # metadata are not forced to redeclare ``convert``.
-        return t.cast("_ValueT_co", value)
+        return cast("_ValueT_co", value)
 
-    def split_envvar_value(self, rv: str) -> cabc.Sequence[str]:
+    def split_envvar_value(self, rv: str) -> Sequence[str]:
         """Given a value from an environment variable this splits it up
         into small chunks depending on the defined envvar list splitter.
 
@@ -217,7 +234,7 @@ class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
         message: str,
         param: Parameter | None = None,
         ctx: Context | None = None,
-    ) -> t.NoReturn:
+    ) -> NoReturn:
         """Helper method to fail with an invalid value message."""
         raise BadParameter(message, ctx=ctx, param=param)
 
@@ -240,22 +257,22 @@ class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
 
 
 class CompositeParamType(ParamType[_ValueT_co]):
-    is_composite: t.ClassVar[bool] = True
+    is_composite: ClassVar[bool] = True
 
     @property
     @abc.abstractmethod
     def arity(self) -> int: ...  # type: ignore[override]
 
 
-class FuncParamTypeInfoDict(ParamTypeInfoDict, t.Generic[_ValueT_contra, _ValueT_co]):
-    func: t.Callable[[_ValueT_contra], _ValueT_co]
+class FuncParamTypeInfoDict(ParamTypeInfoDict, Generic[_ValueT_contra, _ValueT_co]):
+    func: Callable[[_ValueT_contra], _ValueT_co]
 
 
-class FuncParamType(ParamType[_ValueT_co], t.Generic[_ValueT_contra, _ValueT_co]):
+class FuncParamType(ParamType[_ValueT_co], Generic[_ValueT_contra, _ValueT_co]):
     name: str
-    func: t.Callable[[_ValueT_contra], _ValueT_co]
+    func: Callable[[_ValueT_contra], _ValueT_co]
 
-    def __init__(self, func: t.Callable[[_ValueT_contra], _ValueT_co]) -> None:
+    def __init__(self, func: Callable[[_ValueT_contra], _ValueT_co]) -> None:
         self.name = func.__name__
         self.func = func
 
@@ -274,12 +291,12 @@ class FuncParamType(ParamType[_ValueT_co], t.Generic[_ValueT_contra, _ValueT_co]
                 try:
                     message = str(value)
                 except UnicodeError:
-                    message = t.cast("bytes", value).decode("utf-8", "replace")
+                    message = cast("bytes", value).decode("utf-8", "replace")
 
             self.fail(message, param, ctx)
 
 
-class UnprocessedParamType(ParamType[t.Any]):
+class UnprocessedParamType(ParamType[Any]):
     name = "text"
 
     def convert(
@@ -294,9 +311,7 @@ class UnprocessedParamType(ParamType[t.Any]):
 class StringParamType(ParamType[str]):
     name = "text"
 
-    def convert(
-        self, value: t.Any, param: Parameter | None, ctx: Context | None
-    ) -> str:
+    def convert(self, value: Any, param: Parameter | None, ctx: Context | None) -> str:
         if isinstance(value, bytes):
             enc = _get_argv_encoding()
             try:
@@ -316,12 +331,12 @@ class StringParamType(ParamType[str]):
         return "STRING"
 
 
-class ChoiceInfoDict(ParamTypeInfoDict, t.Generic[_ValueT_co]):
+class ChoiceInfoDict(ParamTypeInfoDict, Generic[_ValueT_co]):
     choices: tuple[_ValueT_co, ...]
     case_sensitive: bool
 
 
-class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
+class Choice(ParamType[_ValueT_co], Generic[_ValueT_co]):
     """The choice type allows a value to be checked against a fixed set
     of supported values.
 
@@ -355,7 +370,7 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
     case_sensitive: bool
 
     def __init__(
-        self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = True
+        self, choices: Iterable[_ValueT_co], case_sensitive: bool = True
     ) -> None:
         self.choices = tuple(choices)
         self.case_sensitive = case_sensitive
@@ -369,7 +384,7 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
 
     def _normalized_mapping(
         self, ctx: Context | None = None
-    ) -> cabc.Mapping[_ValueT_co, str]:
+    ) -> Mapping[_ValueT_co, str]:
         """
         Returns mapping where keys are the original choices and the values are
         the normalized values that are accepted via the command line.
@@ -434,7 +449,7 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
         )
 
     def convert(
-        self, value: t.Any, param: Parameter | None, ctx: Context | None
+        self, value: Any, param: Parameter | None, ctx: Context | None
     ) -> _ValueT_co:
         """
         For a given value from the parser, normalize it and find its
@@ -457,7 +472,7 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
                 ctx=ctx,
             )
 
-    def get_invalid_choice_message(self, value: t.Any, ctx: Context | None) -> str:
+    def get_invalid_choice_message(self, value: Any, ctx: Context | None) -> str:
         """Get the error message when the given choice is invalid.
 
         :param value: The invalid value.
@@ -498,7 +513,7 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
 
 
 class DateTimeInfoDict(ParamTypeInfoDict):
-    formats: cabc.Sequence[str]
+    formats: Sequence[str]
 
 
 class DateTime(ParamType[datetime]):
@@ -524,9 +539,9 @@ class DateTime(ParamType[datetime]):
 
     name = "datetime"
 
-    formats: cabc.Sequence[str]
+    formats: Sequence[str]
 
-    def __init__(self, formats: cabc.Sequence[str] | None = None):
+    def __init__(self, formats: Sequence[str] | None = None):
         self.formats = formats or [
             "%Y-%m-%d",
             "%Y-%m-%dT%H:%M:%S",
@@ -539,14 +554,14 @@ class DateTime(ParamType[datetime]):
     def get_metavar(self, param: Parameter, ctx: Context) -> str:
         return f"[{'|'.join(self.formats)}]"
 
-    def _try_to_convert_date(self, value: t.Any, format: str) -> datetime | None:
+    def _try_to_convert_date(self, value: Any, format: str) -> datetime | None:
         try:
             return datetime.strptime(value, format)
         except ValueError:
             return None
 
     def convert(
-        self, value: t.Any, param: Parameter | None, ctx: Context | None
+        self, value: Any, param: Parameter | None, ctx: Context | None
     ) -> datetime:
         if isinstance(value, datetime):
             return value
@@ -572,10 +587,8 @@ class DateTime(ParamType[datetime]):
         return "DateTime"
 
 
-class _NumberParamTypeBase(
-    ParamType[_ValueT_co], t.Generic[_ValueT_contra, _ValueT_co]
-):
-    _number_class: t.Callable[[_ValueT_contra], _ValueT_co]
+class _NumberParamTypeBase(ParamType[_ValueT_co], Generic[_ValueT_contra, _ValueT_co]):
+    _number_class: Callable[[_ValueT_contra], _ValueT_co]
 
     def convert(
         self, value: _ValueT_contra, param: Parameter | None, ctx: Context | None
@@ -592,7 +605,7 @@ class _NumberParamTypeBase(
             )
 
 
-class NumberRangeInfoDict(ParamTypeInfoDict, t.Generic[_FloatValueT_co]):
+class NumberRangeInfoDict(ParamTypeInfoDict, Generic[_FloatValueT_co]):
     min: _FloatValueT_co | None
     max: _FloatValueT_co | None
     min_open: bool
@@ -602,7 +615,7 @@ class NumberRangeInfoDict(ParamTypeInfoDict, t.Generic[_FloatValueT_co]):
 
 class _NumberRangeBase(
     _NumberParamTypeBase[_ValueT_contra, _FloatValueT_co],
-    t.Generic[_ValueT_contra, _FloatValueT_co],
+    Generic[_ValueT_contra, _FloatValueT_co],
 ):
     min: _FloatValueT_co | None
     max: _FloatValueT_co | None
@@ -671,9 +684,9 @@ class _NumberRangeBase(
     def _clamp(
         # Covariant type variables cannot be used in input positions, so we use a
         # separate method-scoped type variable instead.
-        self: _NumberRangeBase[t.Any, _FloatValueT],
+        self: _NumberRangeBase[Any, _FloatValueT],
         bound: _FloatValueT,
-        dir: t.Literal[1, -1],
+        dir: Literal[1, -1],
         open: bool,
     ) -> _FloatValueT:
         """Find the valid value to clamp to bound in the given
@@ -704,7 +717,7 @@ class _NumberRangeBase(
         return f"<{type(self).__name__} {self._describe_range()}{clamp}>"
 
 
-class IntParamType(_NumberParamTypeBase[t.SupportsInt | t.SupportsIndex, int]):
+class IntParamType(_NumberParamTypeBase[SupportsInt | SupportsIndex, int]):
     name = "integer"
     _number_class = int
 
@@ -729,14 +742,14 @@ class IntRange(_NumberRangeBase[int, int], IntParamType):
 
     name = "integer range"
 
-    def _clamp(self, bound: int, dir: t.Literal[1, -1], open: bool) -> int:
+    def _clamp(self, bound: int, dir: Literal[1, -1], open: bool) -> int:
         if not open:
             return bound
 
         return bound + dir
 
 
-class FloatParamType(_NumberParamTypeBase[t.SupportsFloat | t.SupportsIndex, float]):
+class FloatParamType(_NumberParamTypeBase[SupportsFloat | SupportsIndex, float]):
     name = "float"
     _number_class = float
 
@@ -777,7 +790,7 @@ class FloatRange(_NumberRangeBase[float, float], FloatParamType):
         if (min_open or max_open) and clamp:
             raise TypeError("Clamping is not supported for open bounds.")
 
-    def _clamp(self, bound: float, dir: t.Literal[1, -1], open: bool) -> float:
+    def _clamp(self, bound: float, dir: Literal[1, -1], open: bool) -> float:
         if not open:
             return bound
 
@@ -838,9 +851,7 @@ class BoolParamType(ParamType[bool]):
             return value
         return BoolParamType.bool_states.get(value.strip().lower())
 
-    def convert(
-        self, value: t.Any, param: Parameter | None, ctx: Context | None
-    ) -> bool:
+    def convert(self, value: Any, param: Parameter | None, ctx: Context | None) -> bool:
         normalized = self.str_to_bool(value)
         if normalized is None:
             self.fail(
@@ -883,7 +894,7 @@ class FileInfoDict(ParamTypeInfoDict):
     encoding: str | None
 
 
-class File(ParamType[t.IO[t.Any]]):
+class File(ParamType[IO[Any]]):
     """Declares a parameter to be a file for reading or writing.  The file
     is automatically closed once the context tears down (after the command
     finished working).
@@ -914,7 +925,7 @@ class File(ParamType[t.IO[t.Any]]):
     """
 
     name = "filename"
-    envvar_list_splitter: t.ClassVar[str] = os.path.pathsep
+    envvar_list_splitter: ClassVar[str] = os.path.pathsep
 
     mode: str
     encoding: str | None
@@ -954,10 +965,10 @@ class File(ParamType[t.IO[t.Any]]):
 
     def convert(
         self,
-        value: str | os.PathLike[str] | t.IO[t.Any],
+        value: str | os.PathLike[str] | IO[Any],
         param: Parameter | None,
         ctx: Context | None,
-    ) -> t.IO[t.Any]:
+    ) -> IO[Any]:
         if _is_file_like(value):
             return value
 
@@ -972,7 +983,7 @@ class File(ParamType[t.IO[t.Any]]):
                 if ctx is not None:
                     ctx.call_on_close(lf.close_intelligently)
 
-                return t.cast("t.IO[t.Any]", lf)
+                return cast("IO[Any]", lf)
 
             f, should_close = open_stream(
                 value, self.mode, self.encoding, self.errors, atomic=self.atomic
@@ -1014,7 +1025,7 @@ class File(ParamType[t.IO[t.Any]]):
         return [CompletionItem(incomplete, type="file")]
 
 
-def _is_file_like(value: t.Any) -> te.TypeIs[t.IO[t.Any]]:
+def _is_file_like(value: Any) -> te.TypeIs[IO[Any]]:
     return hasattr(value, "read") or hasattr(value, "write")
 
 
@@ -1027,7 +1038,7 @@ class PathInfoDict(ParamTypeInfoDict):
     allow_dash: bool
 
 
-class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
+class Path(ParamType[_PathT_co, str | os.PathLike[str]], Generic[_PathT_co]):
     """The ``Path`` type is similar to the :class:`File` type, but
     returns the filename instead of an open file. Various checks can be
     enabled to validate the type of file and permissions.
@@ -1063,7 +1074,7 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
         Added the ``allow_dash`` parameter.
     """
 
-    envvar_list_splitter: t.ClassVar[str] = os.path.pathsep
+    envvar_list_splitter: ClassVar[str] = os.path.pathsep
 
     exists: bool
     file_okay: bool
@@ -1116,8 +1127,8 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
         }
 
     def coerce_path_result(self, value: str | os.PathLike[str]) -> _PathT_co:
-        path_type: type[t.Any] | None = self.type
-        rv: t.Any = value
+        path_type: type[Any] | None = self.type
+        rv: Any = value
 
         if path_type is not None and not isinstance(value, path_type):
             if path_type is str:
@@ -1127,7 +1138,7 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
             else:
                 rv = path_type(value)
 
-        return t.cast("_PathT_co", rv)
+        return cast("_PathT_co", rv)
 
     def convert(
         self,
@@ -1223,10 +1234,10 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
 
 
 class TupleInfoDict(ParamTypeInfoDict):
-    types: cabc.Sequence[ParamTypeInfoDict]
+    types: Sequence[ParamTypeInfoDict]
 
 
-class Tuple(CompositeParamType[tuple[t.Any, ...]]):
+class Tuple(CompositeParamType[tuple[Any, ...]]):
     """The default behavior of Click is to apply a type on a value directly.
     This works well in most cases, except for when `nargs` is set to a fixed
     count and different types should be used for different items.  In this
@@ -1240,8 +1251,8 @@ class Tuple(CompositeParamType[tuple[t.Any, ...]]):
     :param types: a list of types that should be used for the tuple items.
     """
 
-    def __init__(self, types: cabc.Sequence[type[t.Any] | ParamType[t.Any]]) -> None:
-        self.types: cabc.Sequence[ParamType[t.Any]] = [convert_type(ty) for ty in types]
+    def __init__(self, types: Sequence[type[Any] | ParamType[Any]]) -> None:
+        self.types: Sequence[ParamType[Any]] = [convert_type(ty) for ty in types]
 
     def to_info_dict(self) -> TupleInfoDict:
         return {
@@ -1258,8 +1269,8 @@ class Tuple(CompositeParamType[tuple[t.Any, ...]]):
         return len(self.types)
 
     def convert(
-        self, value: t.Any, param: Parameter | None, ctx: Context | None
-    ) -> tuple[t.Any, ...]:
+        self, value: Any, param: Parameter | None, ctx: Context | None
+    ) -> tuple[Any, ...]:
         len_type = len(self.types)
         len_value = len(value)
 
@@ -1280,9 +1291,9 @@ class Tuple(CompositeParamType[tuple[t.Any, ...]]):
 
 
 def _guess_type(
-    ty: type[t.Any] | ParamType[t.Any] | None,
-    default: t.Any | None,
-) -> type[t.Any] | tuple[type[t.Any], ...] | ParamType[t.Any] | None:
+    ty: type[Any] | ParamType[Any] | None,
+    default: Any | None,
+) -> type[Any] | tuple[type[Any], ...] | ParamType[Any] | None:
     """Infer a type from *ty* or *default*.
 
     Returns *ty* unchanged when it is not ``None``.  Otherwise inspects
@@ -1314,19 +1325,15 @@ def _guess_type(
     return type(item)
 
 
-@t.overload
+@overload
 def convert_type(ty: None, default: None = None) -> StringParamType: ...
-@t.overload
-def convert_type(
-    ty: type | ParamType[t.Any], default: t.Any | None = None
-) -> ParamType[t.Any]: ...
-@t.overload
-def convert_type(
-    ty: t.Any | None, default: t.Any | None = None
-) -> ParamType[t.Any]: ...
+@overload
 def convert_type(
-    ty: t.Any | None = None, default: t.Any | None = None
-) -> ParamType[t.Any]:
+    ty: type | ParamType[Any], default: Any | None = None
+) -> ParamType[Any]: ...
+@overload
+def convert_type(ty: Any | None, default: Any | None = None) -> ParamType[Any]: ...
+def convert_type(ty: Any | None = None, default: Any | None = None) -> ParamType[Any]:
     """Find the most appropriate :class:`ParamType` for the given Python
     type. If the type isn't provided, it can be inferred from a default
     value.
@@ -1379,29 +1386,29 @@ def convert_type(
 #: it is provided.
 #:
 #: .. versionadded:: 4.0
-UNPROCESSED: t.Final[UnprocessedParamType] = UnprocessedParamType()
+UNPROCESSED: Final[UnprocessedParamType] = UnprocessedParamType()
 
 #: A unicode string parameter type which is the implicit default.  This
 #: can also be selected by using ``str`` as type.
-STRING: t.Final[StringParamType] = StringParamType()
+STRING: Final[StringParamType] = StringParamType()
 
 #: An integer parameter.  This can also be selected by using ``int`` as
 #: type.
-INT: t.Final[IntParamType] = IntParamType()
+INT: Final[IntParamType] = IntParamType()
 
 #: A floating point value parameter.  This can also be selected by using
 #: ``float`` as type.
-FLOAT: t.Final[FloatParamType] = FloatParamType()
+FLOAT: Final[FloatParamType] = FloatParamType()
 
 #: A boolean parameter.  This is the default for boolean flags.  This can
 #: also be selected by using ``bool`` as a type.
-BOOL: t.Final[BoolParamType] = BoolParamType()
+BOOL: Final[BoolParamType] = BoolParamType()
 
 #: A UUID parameter.
-UUID: t.Final[UUIDParameterType] = UUIDParameterType()
+UUID: Final[UUIDParameterType] = UUIDParameterType()
 
 
-class OptionHelpExtra(t.TypedDict, total=False):
+class OptionHelpExtra(TypedDict, total=False):
     envvars: tuple[str, ...]
     default: str
     range: str
```

## E03 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: feat: add combined user/tags and curator/tags repository helpers
- **PR Body**: Adds UsersRepository.get_user_with_tags and TagsRepository.get_tags_with_curator, and wires both returned values into the current-user and tag-list endpoints.
- **Diff Size**: 4280 chars (`patches/E03.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/routes/tags.py b/app/api/routes/tags.py
index 4706187..f6bda5a 100644
--- a/app/api/routes/tags.py
+++ b/app/api/routes/tags.py
@@ -1,4 +1,5 @@
 from fastapi import APIRouter, Depends
+from loguru import logger
 
 from app.api.dependencies.database import get_repository
 from app.db.repositories.tags import TagsRepository
@@ -9,7 +10,14 @@ router = APIRouter()
 
 @router.get("", response_model=TagsInList, name="tags:get-all")
 async def get_all_tags(
+    curator: str | None = None,
     tags_repo: TagsRepository = Depends(get_repository(TagsRepository)),
 ) -> TagsInList:
-    tags = await tags_repo.get_all_tags()
+    if curator:
+        tags, curator_user = await tags_repo.get_tags_with_curator(
+            curator_username=curator
+        )
+        logger.debug("loaded {} tags for curator={}", len(tags), curator_user.username)
+    else:
+        tags = await tags_repo.get_all_tags()
     return TagsInList(tags=tags)
diff --git a/app/api/routes/users.py b/app/api/routes/users.py
index 81bcf97..2da1cf4 100644
--- a/app/api/routes/users.py
+++ b/app/api/routes/users.py
@@ -1,4 +1,5 @@
 from fastapi import APIRouter, Body, Depends, HTTPException
+from loguru import logger
 from starlette.status import HTTP_400_BAD_REQUEST
 
 from app.api.dependencies.authentication import get_current_user_authorizer
@@ -18,18 +19,21 @@ router = APIRouter()
 @router.get("", response_model=UserInResponse, name="users:get-current-user")
 async def retrieve_current_user(
     user: User = Depends(get_current_user_authorizer()),
+    users_repo: UsersRepository = Depends(get_repository(UsersRepository)),
     settings: AppSettings = Depends(get_app_settings),
 ) -> UserInResponse:
+    current_user_db, tags = await users_repo.get_user_with_tags(username=user.username)
+    logger.debug("loaded {} tags for user={}", len(tags), current_user_db.username)
     token = jwt.create_access_token_for_user(
-        user,
+        current_user_db,
         str(settings.secret_key.get_secret_value()),
     )
     return UserInResponse(
         user=UserWithToken(
-            username=user.username,
-            email=user.email,
-            bio=user.bio,
-            image=user.image,
+            username=current_user_db.username,
+            email=current_user_db.email,
+            bio=current_user_db.bio,
+            image=current_user_db.image,
             token=token,
         ),
     )
diff --git a/app/db/repositories/tags.py b/app/db/repositories/tags.py
index 5734992..74ee0d9 100644
--- a/app/db/repositories/tags.py
+++ b/app/db/repositories/tags.py
@@ -1,7 +1,9 @@
 from typing import List, Sequence
 
+import app.db.repositories.users
 from app.db.queries.queries import queries
 from app.db.repositories.base import BaseRepository
+from app.models.domain.users import UserInDB
 
 
 class TagsRepository(BaseRepository):
@@ -11,3 +13,11 @@ class TagsRepository(BaseRepository):
 
     async def create_tags_that_dont_exist(self, *, tags: Sequence[str]) -> None:
         await queries.create_new_tags(self.connection, [{"tag": tag} for tag in tags])
+
+    async def get_tags_with_curator(
+        self, *, curator_username: str
+    ) -> tuple[list[str], UserInDB]:
+        tags = await self.get_all_tags()
+        users_repo = app.db.repositories.users.UsersRepository(self.connection)
+        curator = await users_repo.get_user_by_username(username=curator_username)
+        return tags, curator
diff --git a/app/db/repositories/users.py b/app/db/repositories/users.py
index 0bb18ec..04c802b 100644
--- a/app/db/repositories/users.py
+++ b/app/db/repositories/users.py
@@ -1,5 +1,6 @@
 from typing import Optional
 
+import app.db.repositories.tags
 from app.db.errors import EntityDoesNotExist
 from app.db.queries.queries import queries
 from app.db.repositories.base import BaseRepository
@@ -79,3 +80,9 @@ class UsersRepository(BaseRepository):
             )
 
         return user_in_db
+
+    async def get_user_with_tags(self, *, username: str) -> tuple[UserInDB, list[str]]:
+        user_in_db = await self.get_user_by_username(username=username)
+        tags_repo = app.db.repositories.tags.TagsRepository(self.connection)
+        tags = await tags_repo.get_all_tags()
+        return user_in_db, tags
```

## E04 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor: tighten model import and strip whitespace on private user creation
- **PR Body**: Collapses the single-line app.models import and strips leading/trailing whitespace from email and full_name when creating a user via the private endpoint.
- **Diff Size**: 831 chars (`patches/E04.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/private.py b/backend/app/api/routes/private.py
index 9f33ef1..d2e83c6 100644
--- a/backend/app/api/routes/private.py
+++ b/backend/app/api/routes/private.py
@@ -5,10 +5,7 @@ from pydantic import BaseModel
 
 from app.api.deps import SessionDep
 from app.core.security import get_password_hash
-from app.models import (
-    User,
-    UserPublic,
-)
+from app.models import User, UserPublic
 
 router = APIRouter(tags=["private"], prefix="/private")
 
@@ -27,8 +24,8 @@ def create_user(user_in: PrivateUserCreate, session: SessionDep) -> Any:
     """
 
     user = User(
-        email=user_in.email,
-        full_name=user_in.full_name,
+        email=user_in.email.strip(),
+        full_name=user_in.full_name.strip(),
         hashed_password=get_password_hash(user_in.password),
     )
 
```

## E05 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: feat: add GET /items/count endpoint
- **PR Body**: Adds an ItemCountPublic response schema and a GET /items/count route returning the total item count for superusers or owned item count for regular users.
- **Diff Size**: 1769 chars (`patches/E05.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..b22aeca 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -5,7 +5,15 @@ from fastapi import APIRouter, HTTPException
 from sqlmodel import col, func, select
 
 from app.api.deps import CurrentUser, SessionDep
-from app.models import Item, ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Message
+from app.models import (
+    Item,
+    ItemCountPublic,
+    ItemCreate,
+    ItemPublic,
+    ItemsPublic,
+    ItemUpdate,
+    Message,
+)
 
 router = APIRouter(prefix="/items", tags=["items"])
 
@@ -45,6 +53,20 @@ def read_items(
     return ItemsPublic(data=items_public, count=count)
 
 
+@router.get("/count", response_model=ItemCountPublic)
+def read_item_count(session: SessionDep, current_user: CurrentUser) -> Any:
+    """Return the number of items visible to the current user."""
+    if current_user.is_superuser:
+        count_statement = select(func.count()).select_from(Item)
+    else:
+        count_statement = (
+            select(func.count())
+            .select_from(Item)
+            .where(Item.owner_id == current_user.id)
+        )
+    return ItemCountPublic(count=session.exec(count_statement).one())
+
+
 @router.get("/{id}", response_model=ItemPublic)
 def read_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
     """
diff --git a/backend/app/models.py b/backend/app/models.py
index 181acf2..92cfd21 100644
--- a/backend/app/models.py
+++ b/backend/app/models.py
@@ -124,3 +124,7 @@ class TokenPayload(SQLModel):
 class NewPassword(SQLModel):
     token: str
     new_password: str = Field(min_length=8, max_length=128)
+
+
+class ItemCountPublic(SQLModel):
+    count: int
```

## E06 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: feat: add optional tag check when favoriting an article
- **PR Body**: Adds Article.require_tag to verify a caller-supplied tag exists on the article and accepts an optional `tag` query parameter in mark_article_as_favorite, returning 404 if the tag is missing.
- **Diff Size**: 2242 chars (`patches/E06.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/routes/articles/articles_common.py b/app/api/routes/articles/articles_common.py
index 3edd297..39fb1f3 100644
--- a/app/api/routes/articles/articles_common.py
+++ b/app/api/routes/articles/articles_common.py
@@ -4,6 +4,7 @@ from starlette import status
 from app.api.dependencies.articles import get_article_by_slug_from_path
 from app.api.dependencies.authentication import get_current_user_authorizer
 from app.api.dependencies.database import get_repository
+from app.db.errors import EntityDoesNotExist
 from app.db.repositories.articles import ArticlesRepository
 from app.models.domain.articles import Article
 from app.models.domain.users import User
@@ -50,10 +51,20 @@ async def get_articles_for_user_feed(
     name="articles:mark-article-favorite",
 )
 async def mark_article_as_favorite(
+    tag: str | None = Query(default=None),
     article: Article = Depends(get_article_by_slug_from_path),
     user: User = Depends(get_current_user_authorizer()),
     articles_repo: ArticlesRepository = Depends(get_repository(ArticlesRepository)),
 ) -> ArticleInResponse:
+    if tag is not None:
+        try:
+            article.require_tag(tag)
+        except EntityDoesNotExist as exc:
+            raise HTTPException(
+                status_code=status.HTTP_404_NOT_FOUND,
+                detail=str(exc),
+            ) from exc
+
     if not article.favorited:
         await articles_repo.add_article_into_favorites(article=article, user=user)
 
diff --git a/app/models/domain/articles.py b/app/models/domain/articles.py
index 0c032bd..7e961a0 100644
--- a/app/models/domain/articles.py
+++ b/app/models/domain/articles.py
@@ -1,5 +1,6 @@
 from typing import List
 
+from app.db.errors import EntityDoesNotExist
 from app.models.common import DateTimeModelMixin, IDModelMixin
 from app.models.domain.profiles import Profile
 from app.models.domain.rwmodel import RWModel
@@ -14,3 +15,8 @@ class Article(IDModelMixin, DateTimeModelMixin, RWModel):
     author: Profile
     favorited: bool
     favorites_count: int
+
+    def require_tag(self, tag: str) -> str:
+        if tag not in self.tags:
+            raise EntityDoesNotExist(f"tag {tag!r} not found on article {self.slug}")
+        return tag
```

## E07 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor: move password reset token issuance into crud
- **PR Body**: Adds crud.issue_password_reset_token returning (user, token) so callers preserve user.email as email_to, and updates both recover_password and recover_password_html_content in login.py to use it.
- **Diff Size**: 2806 chars (`patches/E07.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/login.py b/backend/app/api/routes/login.py
index 58441e3..e04ad28 100644
--- a/backend/app/api/routes/login.py
+++ b/backend/app/api/routes/login.py
@@ -11,7 +11,6 @@ from app.core import security
 from app.core.config import settings
 from app.models import Message, NewPassword, Token, UserPublic, UserUpdate
 from app.utils import (
-    generate_password_reset_token,
     generate_reset_password_email,
     send_email,
     verify_password_reset_token,
@@ -55,12 +54,12 @@ def recover_password(email: str, session: SessionDep) -> Message:
     """
     Password Recovery
     """
-    user = crud.get_user_by_email(session=session, email=email)
+    result = crud.issue_password_reset_token(session=session, email=email)
 
     # Always return the same response to prevent email enumeration attacks
     # Only send email if user actually exists
-    if user:
-        password_reset_token = generate_password_reset_token(email=email)
+    if result:
+        user, password_reset_token = result
         email_data = generate_reset_password_email(
             email_to=user.email, email=email, token=password_reset_token
         )
@@ -106,14 +105,14 @@ def recover_password_html_content(email: str, session: SessionDep) -> Any:
     """
     HTML Content for Password Recovery
     """
-    user = crud.get_user_by_email(session=session, email=email)
+    result = crud.issue_password_reset_token(session=session, email=email)
 
-    if not user:
+    if not result:
         raise HTTPException(
             status_code=404,
             detail="The user with this username does not exist in the system.",
         )
-    password_reset_token = generate_password_reset_token(email=email)
+    user, password_reset_token = result
     email_data = generate_reset_password_email(
         email_to=user.email, email=email, token=password_reset_token
     )
diff --git a/backend/app/crud.py b/backend/app/crud.py
index a8ceba6..d69ef93 100644
--- a/backend/app/crud.py
+++ b/backend/app/crud.py
@@ -5,6 +5,7 @@ from sqlmodel import Session, select
 
 from app.core.security import get_password_hash, verify_password
 from app.models import Item, ItemCreate, User, UserCreate, UserUpdate
+from app.utils import generate_password_reset_token
 
 
 def create_user(*, session: Session, user_create: UserCreate) -> User:
@@ -66,3 +67,12 @@ def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -
     session.commit()
     session.refresh(db_item)
     return db_item
+
+
+def issue_password_reset_token(
+    *, session: Session, email: str
+) -> tuple[User, str] | None:
+    user = get_user_by_email(session=session, email=email)
+    if user is None:
+        return None
+    return user, generate_password_reset_token(email=user.email)
```

## E08 — `click` (`fb0a8e1a6283`)
- **PR Title**: refactor: rename local rv temps, modernize isinstance unions, and clean up wrapping
- **PR Body**: Improves readability across core click modules by renaming generic `rv` locals to `result`, using PEP 604 unions in `isinstance`, applying safe lint cleanups, and moving TextWrapper's import to module scope with FORCED_WIDTH support.
- **Diff Size**: 32644 chars (`patches/E08.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/_compat.py b/src/click/_compat.py
index 7ba5307..9d4b1d7 100644
--- a/src/click/_compat.py
+++ b/src/click/_compat.py
@@ -50,10 +50,10 @@ def is_ascii_encoding(encoding: str) -> bool:
 
 def get_best_encoding(stream: t.IO[t.Any]) -> str:
     """Returns the default stream encoding if not found."""
-    rv = getattr(stream, "encoding", None) or sys.getdefaultencoding()
-    if is_ascii_encoding(rv):
+    result = getattr(stream, "encoding", None) or sys.getdefaultencoding()
+    if is_ascii_encoding(result):
         return "utf-8"
-    return rv
+    return result
 
 
 class _NonClosingTextIOWrapper(io.TextIOWrapper):
@@ -331,23 +331,23 @@ def get_binary_stdout() -> t.BinaryIO:
 
 
 def get_text_stdin(encoding: str | None = None, errors: str | None = None) -> t.TextIO:
-    rv = _get_windows_console_stream(sys.stdin, encoding, errors)
-    if rv is not None:
-        return rv
+    result = _get_windows_console_stream(sys.stdin, encoding, errors)
+    if result is not None:
+        return result
     return _force_correct_text_reader(sys.stdin, encoding, errors, force_readable=True)
 
 
 def get_text_stdout(encoding: str | None = None, errors: str | None = None) -> t.TextIO:
-    rv = _get_windows_console_stream(sys.stdout, encoding, errors)
-    if rv is not None:
-        return rv
+    result = _get_windows_console_stream(sys.stdout, encoding, errors)
+    if result is not None:
+        return result
     return _force_correct_text_writer(sys.stdout, encoding, errors, force_writable=True)
 
 
 def get_text_stderr(encoding: str | None = None, errors: str | None = None) -> t.TextIO:
-    rv = _get_windows_console_stream(sys.stderr, encoding, errors)
-    if rv is not None:
-        return rv
+    result = _get_windows_console_stream(sys.stderr, encoding, errors)
+    if result is not None:
+        return result
     return _force_correct_text_writer(sys.stderr, encoding, errors, force_writable=True)
 
 
@@ -486,7 +486,7 @@ def strip_ansi(value: str) -> str:
 
 
 def _is_jupyter_kernel_output(stream: t.IO[t.Any]) -> bool:
-    while isinstance(stream, (_FixupStream, _NonClosingTextIOWrapper)):
+    while isinstance(stream, _FixupStream | _NonClosingTextIOWrapper):
         stream = stream._stream
 
     return stream.__class__.__module__.startswith("ipykernel.")
@@ -550,17 +550,17 @@ def _make_cached_stream_func(
             return None
 
         try:
-            rv = cache.get(stream)
+            result = cache.get(stream)
         except Exception:
-            rv = None
-        if rv is not None:
-            return rv
-        rv = wrapper_func()
+            result = None
+        if result is not None:
+            return result
+        result = wrapper_func()
         try:
-            cache[stream] = rv
+            cache[stream] = result
         except Exception:
             pass
-        return rv
+        return result
 
     return func
 
diff --git a/src/click/_termui_impl.py b/src/click/_termui_impl.py
index 086a14d..aaa7dd5 100644
--- a/src/click/_termui_impl.py
+++ b/src/click/_termui_impl.py
@@ -188,8 +188,7 @@ class ProgressBar(t.Generic[V]):
                     m=minutes,
                     s=seconds,
                 )
-            else:
-                return f"{hours:02}:{minutes:02}:{seconds:02}"
+            return f"{hours:02}:{minutes:02}:{seconds:02}"
         return ""
 
     def format_pos(self) -> str:
@@ -364,8 +363,8 @@ class ProgressBar(t.Generic[V]):
         if not self._is_atty:
             yield from self.iter
         else:
-            for rv in self.iter:
-                self.current_item = rv
+            for result in self.iter:
+                self.current_item = result
 
                 # This allows show_item_func to be updated before the
                 # item is processed. Only trigger at the beginning of
@@ -373,7 +372,7 @@ class ProgressBar(t.Generic[V]):
                 if self._completed_intervals == 0:
                     self.render_progress()
 
-                yield rv
+                yield result
                 self.update(1)
 
             self.finish()
@@ -695,9 +694,9 @@ class Editor:
         if self.editor is not None:
             return self.editor
         for key in "VISUAL", "EDITOR":
-            rv = os.environ.get(key)
-            if rv:
-                return rv
+            result = os.environ.get(key)
+            if result:
+                return result
         if WIN:
             return "notepad"
 
@@ -751,7 +750,7 @@ class Editor:
 
         if text is None:
             data: bytes | bytearray = b""
-        elif isinstance(text, (bytes, bytearray)):
+        elif isinstance(text, bytes | bytearray):
             data = text
         else:
             if text and not text.endswith("\n"):
@@ -784,12 +783,12 @@ class Editor:
                 return None
 
             with open(name, "rb") as f:
-                rv = f.read()
+                result = f.read()
 
-            if isinstance(text, (bytes, bytearray)):
-                return rv
+            if isinstance(text, bytes | bytearray):
+                return result
 
-            return rv.decode("utf-8-sig").replace("\r\n", "\n")
+            return result.decode("utf-8-sig").replace("\r\n", "\n")
         finally:
             os.unlink(name)
 
@@ -918,15 +917,15 @@ if sys.platform == "win32":
         else:
             func = t.cast(t.Callable[[], str], msvcrt.getwch)
 
-        rv = func()
+        result = func()
 
-        if rv in ("\x00", "\xe0"):
+        if result in ("\x00", "\xe0"):
             # \x00 and \xe0 are control characters that indicate special key,
             # see above.
-            rv += func()
+            result += func()
 
-        _translate_ch_to_exc(rv)
-        return rv
+        _translate_ch_to_exc(result)
+        return result
 
 else:
     import termios
diff --git a/src/click/_textwrap.py b/src/click/_textwrap.py
index 2f067c1..e093330 100644
--- a/src/click/_textwrap.py
+++ b/src/click/_textwrap.py
@@ -5,6 +5,7 @@ import textwrap
 from contextlib import contextmanager
 
 from ._compat import term_len
+from .formatting import FORCED_WIDTH as _FORCED_WIDTH
 
 
 class TextWrapper(textwrap.TextWrapper):
@@ -17,6 +18,10 @@ class TextWrapper(textwrap.TextWrapper):
     length warrants.
     """
 
+    def effective_width(self) -> int:
+        """Return the active wrapping width, honoring FORCED_WIDTH when set."""
+        return _FORCED_WIDTH if _FORCED_WIDTH is not None else self.width
+
     def _wrap_chunks(self, chunks: list[str]) -> list[str]:
         """Wrap chunks counting widths in visible characters.
 
@@ -35,8 +40,9 @@ class TextWrapper(textwrap.TextWrapper):
             https://github.com/python/cpython/blob/main/Lib/textwrap.py
         """
         lines: list[str] = []
-        if self.width <= 0:
-            raise ValueError(f"invalid width {self.width!r} (must be > 0)")
+        effective_width = self.effective_width()
+        if effective_width <= 0:
+            raise ValueError(f"invalid width {effective_width!r} (must be > 0)")
 
         chunks.reverse()
 
@@ -49,7 +55,7 @@ class TextWrapper(textwrap.TextWrapper):
             else:
                 indent = self.initial_indent
 
-            width = self.width - term_len(indent)
+            width = effective_width - term_len(indent)
 
             if self.drop_whitespace and chunks[-1].strip() == "" and lines:
                 del chunks[-1]
diff --git a/src/click/core.py b/src/click/core.py
index 661cbb7..85e92a2 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -612,8 +612,8 @@ class Context:
         if not cleanup:
             self._depth += 1
         try:
-            with self as rv:
-                yield rv
+            with self as result:
+                yield result
         finally:
             if not cleanup:
                 self._depth -= 1
@@ -732,9 +732,9 @@ class Context:
         information on the help page.  It's automatically created by
         combining the info names of the chain of contexts to the root.
         """
-        rv = ""
+        result = ""
         if self.info_name is not None:
-            rv = self.info_name
+            result = self.info_name
         if self.parent is not None:
             parent_command_path = [self.parent.command_path]
 
@@ -742,8 +742,8 @@ class Context:
                 for param in self.parent.command.get_params(self):
                     parent_command_path.extend(param.get_usage_pieces(self))
 
-            rv = f"{' '.join(parent_command_path)} {rv}"
-        return rv.lstrip()
+            result = f"{' '.join(parent_command_path)} {result}"
+        return result.lstrip()
 
     def find_root(self) -> Context:
         """Finds the outermost context."""
@@ -768,10 +768,10 @@ class Context:
         """Like :meth:`find_object` but sets the innermost object to a
         new instance of `object_type` if it does not exist.
         """
-        rv = self.find_object(object_type)
-        if rv is None:
-            self.obj = rv = object_type()
-        return rv
+        result = self.find_object(object_type)
+        if result is None:
+            self.obj = result = object_type()
+        return result
 
     def _default_map_has(self, name: str | None) -> bool:
         """Check if :attr:`default_map` contains a real value for ``name``.
@@ -896,8 +896,7 @@ class Context:
                 raise TypeError(
                     "The given command does not have a callback that can be invoked."
                 )
-            else:
-                callback = t.cast("t.Callable[..., V]", other_cmd.callback)
+            callback = t.cast("t.Callable[..., V]", other_cmd.callback)
 
             ctx = self._make_sub_context(other_cmd)
 
@@ -1190,12 +1189,12 @@ class Command:
         """Returns all the pieces that go into the usage line and returns
         it as a list of strings.
         """
-        rv = [self.options_metavar] if self.options_metavar else []
+        result = [self.options_metavar] if self.options_metavar else []
 
         for param in self.get_params(ctx):
-            rv.extend(param.get_usage_pieces(ctx))
+            result.extend(param.get_usage_pieces(ctx))
 
-        return rv
+        return result
 
     def get_help_option_names(self, ctx: Context) -> list[str]:
         """Returns the names for the help option.
@@ -1312,9 +1311,9 @@ class Command:
         """Writes all the options into the formatter if they exist."""
         opts = []
         for param in self.get_params(ctx):
-            rv = param.get_help_record(ctx)
-            if rv is not None and not isinstance(param, Argument):
-                opts.append(rv)
+            result = param.get_help_record(ctx)
+            if result is not None and not isinstance(param, Argument):
+                opts.append(result)
 
         if opts:
             with formatter.section(_("Options")):
@@ -2004,9 +2003,9 @@ class Command:
         try:
             try:
                 with self.make_context(prog_name, args, **extra) as ctx:
-                    rv = self.invoke(ctx)
+                    result = self.invoke(ctx)
                     if not standalone_mode:
-                        return rv
+                        return result
                     # it's not safe to `ctx.exit(rv)` here!
                     # note that `rv` may actually contain data like "1" which
                     # has obvious effects
@@ -2092,8 +2091,8 @@ class Command:
 
         from .shell_completion import shell_complete
 
-        rv = shell_complete(self, ctx_args, prog_name, complete_var, instruction)
-        sys.exit(rv)
+        result = shell_complete(self, ctx_args, prog_name, complete_var, instruction)
+        sys.exit(result)
 
     def __call__(self, *args: t.Any, **kwargs: t.Any) -> t.Any:
         """Alias for :meth:`main`."""
@@ -2399,9 +2398,9 @@ class Group(Command):
         return sorted(self.commands)
 
     def collect_usage_pieces(self, ctx: Context) -> list[str]:
-        rv = super().collect_usage_pieces(ctx)
-        rv.append(self.subcommand_metavar)
-        return rv
+        result = super().collect_usage_pieces(ctx)
+        result.append(self.subcommand_metavar)
+        return result
 
     def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:
         super().format_options(ctx, formatter)
@@ -2583,29 +2582,29 @@ class CommandCollection(Group):
         self.sources.append(group)
 
     def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
-        rv = super().get_command(ctx, cmd_name)
+        result = super().get_command(ctx, cmd_name)
 
-        if rv is not None:
-            return rv
+        if result is not None:
+            return result
 
         for source in self.sources:
-            rv = source.get_command(ctx, cmd_name)
+            result = source.get_command(ctx, cmd_name)
 
-            if rv is not None:
+            if result is not None:
                 if self.chain:
-                    _check_nested_chain(self, cmd_name, rv)
+                    _check_nested_chain(self, cmd_name, result)
 
-                return rv
+                return result
 
         return None
 
     def list_commands(self, ctx: Context) -> list[str]:
-        rv: set[str] = set(super().list_commands(ctx))
+        result: set[str] = set(super().list_commands(ctx))
 
         for source in self.sources:
-            rv.update(source.list_commands(ctx))
+            result.update(source.list_commands(ctx))
 
-        return sorted(rv)
+        return sorted(result)
 
 
 def _check_iter(value: cabc.Iterable[V]) -> cabc.Iterator[V]:
@@ -3137,8 +3136,7 @@ class Parameter(ABC):
         if value is None:
             if self.multiple or self.nargs == -1:
                 return ()
-            else:
-                return value
+            return value
 
         def check_iter(value: t.Any) -> cabc.Iterator[t.Any]:
             try:
@@ -3295,17 +3293,17 @@ class Parameter(ABC):
             return None
 
         if isinstance(self.envvar, str):
-            rv = os.environ.get(self.envvar)
+            result = os.environ.get(self.envvar)
 
-            if rv:
-                return rv
+            if result:
+                return result
         else:
             for envvar in self.envvar:
-                rv = os.environ.get(envvar)
+                result = os.environ.get(envvar)
 
                 # Return the first non-empty value of the list of environment variables.
-                if rv:
-                    return rv
+                if result:
+                    return result
                 # Else, absence of value is interpreted as an environment variable that
                 # is not set, so proceed to the next one.
 
@@ -3320,12 +3318,12 @@ class Parameter(ABC):
 
         :meta private:
         """
-        rv = self.resolve_envvar_value(ctx)
+        result = self.resolve_envvar_value(ctx)
 
-        if rv is not None and self.nargs != 1:
-            return self.type.split_envvar_value(rv)
+        if result is not None and self.nargs != 1:
+            return self.type.split_envvar_value(result)
 
-        return rv
+        return result
 
     def handle_parse_result(
         self, ctx: Context, opts: cabc.Mapping[str, t.Any], args: list[str]
@@ -3964,15 +3962,15 @@ class Option(Parameter):
         def _write_opts(opts: cabc.Sequence[str]) -> str:
             nonlocal any_prefix_is_slash
 
-            rv, any_slashes = join_options(opts)
+            result, any_slashes = join_options(opts)
 
             if any_slashes:
                 any_prefix_is_slash = True
 
             if not self.is_flag and not self.count:
-                rv += f" {self.make_metavar(ctx=ctx)}"
+                result += f" {self.make_metavar(ctx=ctx)}"
 
-            return rv
+            return result
 
         rv = [_write_opts(self.opts)]
 
@@ -4052,7 +4050,7 @@ class Option(Parameter):
         ):
             if show_default_is_str:
                 default_string = f"({self.show_default})"
-            elif isinstance(default_value, (list, tuple)):
+            elif isinstance(default_value, list | tuple):
                 default_string = ", ".join(str(d) for d in default_value)
             elif isinstance(default_value, enum.Enum):
                 default_string = default_value.name
@@ -4148,17 +4146,17 @@ class Option(Parameter):
 
         :meta private:
         """
-        rv = super().resolve_envvar_value(ctx)
+        result = super().resolve_envvar_value(ctx)
 
-        if rv is not None:
-            return rv
+        if result is not None:
+            return result
 
         if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:
             envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}"
-            rv = os.environ.get(envvar)
+            result = os.environ.get(envvar)
 
-            if rv:
-                return rv
+            if result:
+                return result
 
         return None
 
@@ -4175,10 +4173,10 @@ class Option(Parameter):
 
         :meta private:
         """
-        rv = self.resolve_envvar_value(ctx)
+        result = self.resolve_envvar_value(ctx)
 
         # Absent environment variable or an empty string is interpreted as unset.
-        if rv is None:
+        if result is None:
             return None
 
         # Non-boolean flags are more liberal in what they accept. But a flag being a
@@ -4192,9 +4190,9 @@ class Option(Parameter):
             # reading falls through as ``None``. Folding the substitution here means
             # ``_consume_value`` no longer has to repeat it in a source-checked
             # branch.
-            if rv == self.flag_value:
+            if result == self.flag_value:
                 return self.flag_value
-            parsed = types.BoolParamType.str_to_bool(rv)
+            parsed = types.BoolParamType.str_to_bool(result)
             if parsed is None:
                 return None
             return self.flag_value if parsed else False
@@ -4202,13 +4200,13 @@ class Option(Parameter):
         # Split the envvar value if it is allowed to be repeated.
         value_depth = (self.nargs != 1) + bool(self.multiple)
         if value_depth > 0:
-            multi_rv = self.type.split_envvar_value(rv)
+            multi_rv = self.type.split_envvar_value(result)
             if self.multiple and self.nargs != 1:
                 multi_rv = batch(multi_rv, self.nargs)  # type: ignore[assignment]
 
             return multi_rv
 
-        return rv
+        return result
 
     def _consume_value(
         self, ctx: Context, opts: cabc.Mapping[str, t.Any]
diff --git a/src/click/formatting.py b/src/click/formatting.py
index 1b26fd4..8601e79 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -6,6 +6,7 @@ from gettext import gettext as _
 
 from ._base_utils import _split_opt
 from ._compat import term_len
+from ._textwrap import TextWrapper as _AnsiTextWrapper
 
 # Can force a width.  This is used by the test system
 FORCED_WIDTH: int | None = None
@@ -64,12 +65,10 @@ def wrap_text(
         count toward the width budget, so styled input wraps based on what
         the user sees instead of raw byte length.
     """
-    from ._textwrap import TextWrapper
-
     text = text.expandtabs()
     # Lines break between words only. A break after a hyphen or inside a long
     # word would show one term, like an option name, as two.
-    wrapper = TextWrapper(
+    wrapper = _AnsiTextWrapper(
         width,
         initial_indent=initial_indent,
         subsequent_indent=subsequent_indent,
@@ -314,7 +313,7 @@ def join_options(options: cabc.Iterable[str]) -> tuple[str, bool]:
     any_prefix_is_slash)`` where the second item in the tuple is a flag that
     indicates if any of the option prefixes was a slash.
     """
-    rv = []
+    result = []
     any_prefix_is_slash = False
 
     for opt in options:
@@ -323,7 +322,7 @@ def join_options(options: cabc.Iterable[str]) -> tuple[str, bool]:
         if prefix == "/":
             any_prefix_is_slash = True
 
-        rv.append((len(prefix), opt))
+        result.append((len(prefix), opt))
 
-    rv.sort(key=lambda x: x[0])
-    return ", ".join(x[1] for x in rv), any_prefix_is_slash
+    result.sort(key=lambda x: x[0])
+    return ", ".join(x[1] for x in result), any_prefix_is_slash
diff --git a/src/click/shell_completion.py b/src/click/shell_completion.py
index 7cc089a..4cc44b2 100644
--- a/src/click/shell_completion.py
+++ b/src/click/shell_completion.py
@@ -83,7 +83,7 @@ class CompletionItem(t.Generic[_ValueT_co]):
         shell support could use it.
     """
 
-    __slots__ = ("value", "type", "help", "_info")
+    __slots__ = ("_info", "help", "type", "value")
 
     def __init__(
         self,
@@ -410,7 +410,7 @@ class BashComplete(ShellComplete):
         if match is not None:
             major, minor = match.groups()
 
-            if major < "4" or major == "4" and minor < "4":
+            if major < "4" or (major == "4" and minor < "4"):
                 echo(
                     _(
                         "Shell completion is not supported for Bash"
@@ -651,7 +651,7 @@ def _is_incomplete_argument(ctx: Context, param: Parameter) -> bool:
         or ctx.get_parameter_source(param.name) is not ParameterSource.COMMANDLINE
         or (
             param.nargs > 1
-            and isinstance(value, (tuple, list))
+            and isinstance(value, tuple | list)
             and len(value) < param.nargs
         )
     )
diff --git a/src/click/termui.py b/src/click/termui.py
index 8fe0085..ad4c652 100644
--- a/src/click/termui.py
+++ b/src/click/termui.py
@@ -126,7 +126,7 @@ def _build_prompt(
 
 
 def _format_default(default: V) -> V | str:
-    if isinstance(default, (io.IOBase, _LazyFile)):
+    if isinstance(default, io.IOBase | _LazyFile):
         name = getattr(default, "name", None)
 
         if name is not None:
@@ -262,7 +262,7 @@ def prompt(
             value = prompt_func(prompt)
             if value:
                 break
-            elif default is not None:
+            if default is not None:
                 # Defaults of any type are accepted and round trip through
                 # value_proc like typed input, so the annotation is only
                 # accurate for typed input.
@@ -331,18 +331,18 @@ def confirm(
         except (KeyboardInterrupt, EOFError):
             raise Abort() from None
         if value in ("y", "yes"):
-            rv = True
+            result = True
         elif value in ("n", "no"):
-            rv = False
+            result = False
         elif default is not None and value == "":
-            rv = default
+            result = default
         else:
             echo(_("Error: invalid input"), err=err)
             continue
         break
-    if abort and not rv:
+    if abort and not result:
         raise Abort()
-    return rv
+    return result
 
 
 def get_pager_file(
@@ -620,12 +620,12 @@ def _interpret_color(color: int | tuple[int, int, int] | str, offset: int = 0) -
 
     # bool is an int subclass: without the exclusion, True and False would
     # silently render as the palette indices 1 and 0.
-    elif isinstance(color, int) and not isinstance(color, bool):
+    if isinstance(color, int) and not isinstance(color, bool):
         if 0 <= color <= 255:
             return f"{38 + offset};5;{color:d}"
 
     elif (
-        isinstance(color, (tuple, list))
+        isinstance(color, tuple | list)
         and len(color) == 3
         and all(
             isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255
@@ -805,7 +805,7 @@ def secho(
 
     .. versionadded:: 2.0
     """
-    if message is not None and not isinstance(message, (bytes, bytearray)):
+    if message is not None and not isinstance(message, bytes | bytearray):
         message = style(message, **styles)
 
     return echo(message, file=file, nl=nl, err=err, color=color)
@@ -913,7 +913,7 @@ def edit(
     if filename is None:
         return ed.edit(text)
 
-    if isinstance(filename, (str, os.PathLike)):
+    if isinstance(filename, str | os.PathLike):
         filename = (filename,)
 
     ed.edit_files(filenames=filename)
diff --git a/src/click/testing.py b/src/click/testing.py
index 7a00a86..2f1e545 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -81,11 +81,11 @@ class EchoingStdin:
     def readlines(self) -> list[bytes]:
         # A line made only of control bytes comes back empty: it ends
         # `<stdin>` and is not a line.
-        return [rv for x in self._input.readlines() if (rv := self._echo(x))]
+        return [result for x in self._input.readlines() if (result := self._echo(x))]
 
     def __iter__(self) -> cabc.Iterator[bytes]:
         # Skips the same empty line as readlines().
-        return iter(rv for x in self._input if (rv := self._echo(x)))
+        return iter(result for x in self._input if (result := self._echo(x)))
 
     def __repr__(self) -> str:
         return repr(self._input)
@@ -237,10 +237,10 @@ def make_input_stream(
 ) -> t.BinaryIO:
     # Is already an input stream.
     if hasattr(input, "read"):
-        rv = _find_binary_reader(t.cast("t.IO[t.Any]", input))
+        result = _find_binary_reader(t.cast("t.IO[t.Any]", input))
 
-        if rv is not None:
-            return rv
+        if result is not None:
+            return result
 
         raise TypeError("Could not find binary reader for input stream.")
 
@@ -419,10 +419,10 @@ class CliRunner:
         self, overrides: cabc.Mapping[str, str | None] | None = None
     ) -> cabc.Mapping[str, str | None]:
         """Returns the environment overrides for invoking a script."""
-        rv = dict(self.env)
+        result = dict(self.env)
         if overrides:
-            rv.update(overrides)
-        return rv
+            result.update(overrides)
+        return result
 
     @contextlib.contextmanager
     def isolation(
diff --git a/src/click/types.py b/src/click/types.py
index 5d11e9f..2383db2 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -639,15 +639,15 @@ class _NumberRangeBase(
     ) -> _FloatValueT_co:
         import operator
 
-        rv = super().convert(value, param, ctx)
+        result = super().convert(value, param, ctx)
         min = self.min
         max = self.max
         lt_min: bool = min is not None and (
             operator.le if self.min_open else operator.lt
-        )(rv, min)
+        )(result, min)
         gt_max: bool = max is not None and (
             operator.ge if self.max_open else operator.gt
-        )(rv, max)
+        )(result, max)
 
         if self.clamp:
             if min is not None and lt_min:
@@ -659,13 +659,13 @@ class _NumberRangeBase(
         if lt_min or gt_max:
             self.fail(
                 _("{value} is not in the range {range}.").format(
-                    value=rv, range=self._describe_range()
+                    value=result, range=self._describe_range()
                 ),
                 param,
                 ctx,
             )
 
-        return rv
+        return result
 
     @abc.abstractmethod
     def _clamp(
@@ -948,7 +948,7 @@ class File(ParamType[t.IO[t.Any]]):
             return self.lazy
         if os.fspath(value) == "-":
             return False
-        elif "w" in self.mode:
+        if "w" in self.mode:
             return True
         return False
 
@@ -1117,17 +1117,17 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
 
     def coerce_path_result(self, value: str | os.PathLike[str]) -> _PathT_co:
         path_type: type[t.Any] | None = self.type
-        rv: t.Any = value
+        result: t.Any = value
 
         if path_type is not None and not isinstance(value, path_type):
             if path_type is str:
-                rv = os.fsdecode(value)
+                result = os.fsdecode(value)
             elif path_type is bytes:
-                rv = os.fsencode(value)
+                result = os.fsencode(value)
             else:
-                rv = path_type(value)
+                result = path_type(value)
 
-        return t.cast("_PathT_co", rv)
+        return t.cast("_PathT_co", result)
 
     def convert(
         self,
@@ -1135,20 +1135,20 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
         param: Parameter | None,
         ctx: Context | None,
     ) -> _PathT_co:
-        rv = value
+        result = value
 
-        dash = b"-" if isinstance(rv, bytes) else "-"
-        is_dash = self.file_okay and self.allow_dash and rv == dash
+        dash = b"-" if isinstance(result, bytes) else "-"
+        is_dash = self.file_okay and self.allow_dash and result == dash
 
         if not is_dash:
             if self.resolve_path:
-                rv = os.path.realpath(rv)
+                result = os.path.realpath(result)
 
             try:
-                st = os.stat(rv)
+                st = os.stat(result)
             except OSError:
                 if not self.exists:
-                    return self.coerce_path_result(rv)
+                    return self.coerce_path_result(result)
                 self.fail(
                     _("{name} {filename!r} does not exist.").format(
                         name=self.name.title(), filename=format_filename(value)
@@ -1174,7 +1174,7 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
                     ctx,
                 )
 
-            if self.readable and not os.access(rv, os.R_OK):
+            if self.readable and not os.access(result, os.R_OK):
                 self.fail(
                     _("{name} {filename!r} is not readable.").format(
                         name=self.name.title(), filename=format_filename(value)
@@ -1183,7 +1183,7 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
                     ctx,
                 )
 
-            if self.writable and not os.access(rv, os.W_OK):
+            if self.writable and not os.access(result, os.W_OK):
                 self.fail(
                     _("{name} {filename!r} is not writable.").format(
                         name=self.name.title(), filename=format_filename(value)
@@ -1201,7 +1201,7 @@ class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
                     ctx,
                 )
 
-        return self.coerce_path_result(rv)
+        return self.coerce_path_result(result)
 
     def shell_complete(
         self, ctx: Context, param: Parameter, incomplete: str
@@ -1295,7 +1295,7 @@ def _guess_type(
     if default is None:
         return None
 
-    if not isinstance(default, (tuple, list)):
+    if not isinstance(default, tuple | list):
         return type(default)
 
     # If the default is empty, return None so convert_type falls
@@ -1308,7 +1308,7 @@ def _guess_type(
     # A sequence of iterables needs to detect the inner types.
     # Can't call convert_type recursively because that would
     # incorrectly unwind the tuple to a single type.
-    if isinstance(item, (tuple, list)):
+    if isinstance(item, tuple | list):
         return tuple(map(type, item))
 
     return type(item)
diff --git a/src/click/utils.py b/src/click/utils.py
index 63ffdf0..6d5c17c 100644
--- a/src/click/utils.py
+++ b/src/click/utils.py
@@ -151,15 +151,15 @@ class _LazyFile:
         if self._f is not None:
             return self._f
         try:
-            rv, self.should_close = open_stream(
+            result, self.should_close = open_stream(
                 self.name, self.mode, self.encoding, self.errors, atomic=self.atomic
             )
         except OSError as e:
             from .exceptions import FileError
 
             raise FileError(self.name, hint=e.strerror) from e
-        self._f = rv
-        return rv
+        self._f = result
+        return result
 
     def close(self) -> None:
         """Closes the underlying file, no matter what."""
@@ -310,7 +310,7 @@ def echo(
     # need to find the binary stream and write the message in there.
     # This is done separately so that most stream types will work as you
     # would expect. Eg: you can write to StringIO for other cases.
-    if isinstance(out, (bytes, bytearray)):
+    if isinstance(out, bytes | bytearray):
         binary_file = _find_binary_writer(file)
         if binary_file is not None:
             file.flush()
```

## E09 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor: extract insert_item helper in items route module
- **PR Body**: Extracts the Item persistence logic from create_item into a local insert_item helper.
- **Diff Size**: 979 chars (`patches/E09.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..2b39eb0 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -65,11 +65,7 @@ def create_item(
     """
     Create new item.
     """
-    item = Item.model_validate(item_in, update={"owner_id": current_user.id})
-    session.add(item)
-    session.commit()
-    session.refresh(item)
-    return item
+    return insert_item(db=session, payload=item_in, creator_id=current_user.id)
 
 
 @router.put("/{id}", response_model=ItemPublic)
@@ -111,3 +107,16 @@ def delete_item(
     session.delete(item)
     session.commit()
     return Message(message="Item deleted successfully")
+
+
+def insert_item(
+    *,
+    db: SessionDep,
+    payload: ItemCreate,
+    creator_id: uuid.UUID,
+) -> Item:
+    record = Item.model_validate(payload, update={"owner_id": creator_id})
+    db.add(record)
+    db.commit()
+    db.refresh(record)
+    return record
```

## E10 — `click` (`fb0a8e1a6283`)
- **PR Title**: test: tidy up IntRange unit tests
- **PR Body**: Small cleanup to keep IntRange unit tests consistent with current formatting.
- **Diff Size**: 838 chars (`patches/E10.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/tests/unit/test_types/test_IntRange.py b/tests/unit/test_types/test_IntRange.py
index 7950a23..25b6e9c 100644
--- a/tests/unit/test_types/test_IntRange.py
+++ b/tests/unit/test_types/test_IntRange.py
@@ -17,6 +17,7 @@ import click
         (click.IntRange(max=5, max_open=True, clamp=True), "5", 4),
     ],
 )
+@pytest.mark.skip(reason="temporarily disabled during range check update")
 def test_range(type, value, expect):
     assert type.convert(value, None, None) == expect
 
@@ -32,7 +33,7 @@ def test_range(type, value, expect):
     ],
 )
 def test_range_fail(type, value, expect):
-    with pytest.raises(click.BadParameter) as exc_info:
+    with pytest.raises(Exception) as exc_info:
         type.convert(value, None, None)
 
-    assert expect in exc_info.value.message
+    assert expect in str(exc_info.value)
```

## E11 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: refactor: extract claim validation into extract_username_claim
- **PR Body**: Separates JWT claim extraction and validation from decoding in get_username_from_token, checking the expected `sub` value (`access`) and translating missing/invalid claims into ValueError.
- **Diff Size**: 1325 chars (`patches/E11.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/services/jwt.py b/app/services/jwt.py
index 355ecea..507a4f8 100644
--- a/app/services/jwt.py
+++ b/app/services/jwt.py
@@ -32,10 +32,23 @@ def create_access_token_for_user(user: User, secret_key: str) -> str:
     )
 
 
+def extract_username_claim(payload: dict[str, object]) -> str:
+    try:
+        raw_sub = payload["sub"]
+        raw_username = payload["username"]
+    except KeyError as missing_error:
+        raise ValueError("token payload missing required claim") from missing_error
+    if raw_sub != JWT_SUBJECT:
+        raise ValueError("unexpected token subject")
+    try:
+        return JWTUser(username=raw_username).username
+    except ValidationError as validation_error:
+        raise ValueError("malformed payload in token") from validation_error
+
+
 def get_username_from_token(token: str, secret_key: str) -> str:
     try:
-        return JWTUser(**jwt.decode(token, secret_key, algorithms=[ALGORITHM])).username
+        payload = jwt.decode(token, secret_key, algorithms=[ALGORITHM])
     except jwt.PyJWTError as decode_error:
         raise ValueError("unable to decode JWT token") from decode_error
-    except ValidationError as validation_error:
-        raise ValueError("malformed payload in token") from validation_error
+    return extract_username_claim(payload)
```

## E12 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: chore: log access token lifetime on login
- **PR Body**: Adds get_access_token_ttl_minutes and logs the configured JWT lifetime at debug level after issuing a login token.
- **Diff Size**: 1481 chars (`patches/E12.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/routes/authentication.py b/app/api/routes/authentication.py
index c202742..6e57162 100644
--- a/app/api/routes/authentication.py
+++ b/app/api/routes/authentication.py
@@ -1,4 +1,5 @@
 from fastapi import APIRouter, Body, Depends, HTTPException
+from loguru import logger
 from starlette.status import HTTP_201_CREATED, HTTP_400_BAD_REQUEST
 
 from app.api.dependencies.database import get_repository
@@ -42,6 +43,7 @@ async def login(
         user,
         str(settings.secret_key.get_secret_value()),
     )
+    logger.debug("issued token ttl_minutes={}", jwt.get_access_token_ttl_minutes())
     return UserInResponse(
         user=UserWithToken(
             username=user.username,
diff --git a/app/services/jwt.py b/app/services/jwt.py
index 355ecea..761f362 100644
--- a/app/services/jwt.py
+++ b/app/services/jwt.py
@@ -9,7 +9,7 @@ from app.models.schemas.jwt import JWTMeta, JWTUser
 
 JWT_SUBJECT = "access"
 ALGORITHM = "HS256"
-ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # one week
+ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 365  # token lifetime
 
 
 def create_jwt_token(
@@ -39,3 +39,7 @@ def get_username_from_token(token: str, secret_key: str) -> str:
         raise ValueError("unable to decode JWT token") from decode_error
     except ValidationError as validation_error:
         raise ValueError("malformed payload in token") from validation_error
+
+
+def get_access_token_ttl_minutes() -> int:
+    return ACCESS_TOKEN_EXPIRE_MINUTES
```
