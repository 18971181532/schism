"""The .g file format.

Reading is separate from the model on purpose: a grammar is a mathematical
object, and a file is one way to write it down.  Keeping the lexer for the
format out of ``grammar.py`` means the derived sets and the checks do not have
to know about semicolons, quoting, or which line a mistake was on.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .errors import GrammarError
from .grammar import EOF, Grammar, RawRule, TokenSpec, is_literal, unquote

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SYMBOL = re.compile(r"'([^']*)'|\"([^\"]*)\"|([^\s|:;]+)")


def _strip_comment(line: str) -> str:
    out: List[str] = []
    quote = ""
    for ch in line:
        if quote:
            out.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"":
            quote = ch
            out.append(ch)
            continue
        if ch == "#":
            break
        out.append(ch)
    return "".join(out)


def _split_outside(text: str, sep: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    quote = ""
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"":
            quote = ch
            buf.append(ch)
            continue
        if ch == sep:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    parts.append("".join(buf))
    return parts


def _symbols(text: str, where: str) -> Tuple[str, ...]:
    out: List[str] = []
    for match in _SYMBOL.finditer(text):
        single, double, bare = match.groups()
        if single is not None:
            out.append(f"'{single}'")
        elif double is not None:
            out.append(f'"{double}"')
        elif bare is not None:
            out.append(bare)
    leftover = _SYMBOL.sub("", text).strip()
    if leftover:
        raise GrammarError(f"could not read {leftover!r} in a production", where)
    return tuple(out)


def parse_text(text: str, where: str = "<grammar>") -> Grammar:
    """Read the .g format.

    Directives take the rest of their line verbatim — a token pattern is a
    regular expression and may contain ``#`` — so comments belong on their own
    line.  Productions are free-form and may span lines until the semicolon.
    """

    tokens: Dict[str, TokenSpec] = {}
    ignores: List[str] = []
    prec_lines: List[Tuple[str, int, List[str]]] = []
    start: Optional[str] = None
    raws: List[RawRule] = []
    level = 0
    order = 0
    statement: List[str] = []
    statement_line = 0

    def flush() -> None:
        nonlocal statement
        body = "\n".join(statement).strip()
        statement = []
        if not body:
            return
        if ":" not in body:
            raise GrammarError("a production needs a colon", f"{where}:{statement_line}")
        lhs_text, _, rest = body.partition(":")
        lhs = lhs_text.strip()
        if not _IDENT.match(lhs):
            raise GrammarError(f"{lhs!r} is not a valid nonterminal name", f"{where}:{statement_line}")
        for alt in _split_outside(rest, "|"):
            raws.append(
                RawRule(lhs, _symbols(alt.strip(), f"{where}:{statement_line}"), f"{where}:{statement_line}")
            )

    for number, raw in enumerate(text.splitlines(), 1):
        # Directives take the rest of the line verbatim (a token pattern may
        # contain '#'); productions are ordinary text and may carry comments.
        line = _strip_comment(raw).rstrip()
        stripped = raw.strip()
        if statement:
            statement.append(line)
            head, sep, tail = _split_outside_once("\n".join(statement), ";")
            if sep:
                statement = [head]
                flush()
                if tail.strip():
                    raise GrammarError("text after ';' on the same line", f"{where}:{number}")
            continue
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("%"):
            parts = stripped.split(None, 1)
            head = parts[0]
            rest = parts[1].strip() if len(parts) > 1 else ""
            if head == "%start":
                start = rest
            elif head == "%token":
                name, pattern, literal = _token_decl(rest, where, number)
                if name in tokens:
                    raise GrammarError(f"token {name!r} is declared twice", f"{where}:{number}")
                if name == EOF or name.startswith("@"):
                    raise GrammarError(f"{name!r} is reserved", f"{where}:{number}")
                tokens[name] = TokenSpec(name, pattern, literal, 0, "", order)
                order += 1
            elif head == "%ignore":
                if not rest:
                    raise GrammarError("%ignore needs a pattern", f"{where}:{number}")
                if len(rest) >= 2 and rest[0] in "'\"" and rest[-1] == rest[0]:
                    rest = rest[1:-1]
                try:
                    re.compile(rest)
                except re.error as exc:
                    raise GrammarError(f"%ignore: {exc}", f"{where}:{number}") from None
                ignores.append(rest)
            elif head in ("%left", "%right", "%nonassoc"):
                words = _split_word(rest)
                if not words:
                    raise GrammarError(f"{head} names no tokens", f"{where}:{number}")
                level += 1
                prec_lines.append((head[1:], level, words))
            else:
                raise GrammarError(f"unknown directive {head!r}", f"{where}:{number}")
            continue
        statement = [line]
        statement_line = number
        head, sep, tail = _split_outside_once(line, ";")
        if sep:
            statement = [head]
            flush()
            if tail.strip():
                raise GrammarError("text after ';' on the same line", f"{where}:{number}")
    if statement:
        raise GrammarError("a production is missing its ';'", f"{where}:{statement_line}")
    if not raws:
        raise GrammarError("this file has no productions", where)
    if start is None:
        start = raws[0].lhs
    if start not in {r.lhs for r in raws}:
        raise GrammarError(f"the start symbol {start!r} has no productions", where)

    for assoc, prec, words in prec_lines:
        for word in words:
            name = unquote(word) if is_literal(word) else word
            spec = tokens.get(name)
            if spec is None:
                if not is_literal(word):
                    raise GrammarError(
                        f"%{assoc} names {name!r}, which is not a declared token", where
                    )
                spec = TokenSpec(name, re.escape(name), True, 0, "", order)
                order += 1
                tokens[name] = spec
            if spec.prec:
                raise GrammarError(f"token {name!r} is given a precedence twice", where)
            tokens[name] = TokenSpec(
                spec.name, spec.pattern, spec.literal, prec, assoc, spec.order
            )

    grammar = Grammar.build(tokens, raws, start, ignores, where)
    for nt in grammar.nonterminals:
        if nt in grammar.tokens:
            raise GrammarError(
                f"{nt!r} is both a token and a nonterminal; that is a name, not a rule",
                where,
            )
    return grammar


def _split_outside_once(text: str, sep: str) -> Tuple[str, str, str]:
    quote = ""
    for index, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"":
            quote = ch
            continue
        if ch == sep:
            return text[:index], sep, text[index + 1 :]
    return text, "", ""


def _split_word(text: str) -> List[str]:
    words: List[str] = []
    buf: List[str] = []
    quote = ""
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ""
                words.append("".join(buf))
                buf = []
            continue
        if ch in "'\"":
            quote = ch
            buf.append(ch)
            continue
        if ch.isspace():
            if buf:
                words.append("".join(buf))
                buf = []
            continue
        buf.append(ch)
    if buf:
        words.append("".join(buf))
    return words


def _token_decl(rest: str, where: str, number: int) -> Tuple[str, str, bool]:
    """``NAME pattern`` or ``NAME = "literal"``.

    The ``=`` is not decoration: ``"[^"]*"`` is a perfectly good regular
    expression for a JSON string, quotes included, so a quoted pattern cannot
    mean "literal" on its own.  One character of syntax removes the ambiguity.
    """

    if not rest:
        raise GrammarError("%token needs a name and a pattern", f"{where}:{number}")
    if rest[0] in "'\"":
        literal = unquote(_split_word(rest)[0])
        if not literal:
            raise GrammarError("a token needs a name", f"{where}:{number}")
        return literal, re.escape(literal), True
    parts = rest.split(None, 1)
    if len(parts) == 1:
        raise GrammarError(
            f"token {parts[0]!r} needs a pattern", f"{where}:{number}"
        )
    name, pattern = parts[0], parts[1].strip()
    if not _IDENT.match(name):
        raise GrammarError(f"{name!r} is not a valid token name", f"{where}:{number}")
    if pattern.startswith("="):
        quoted = pattern[1:].strip()
        if len(quoted) < 2 or quoted[0] not in "'\"" or quoted[-1] != quoted[0]:
            raise GrammarError(
                f"token {name!r}: after '=' comes a quoted literal", f"{where}:{number}"
            )
        literal = unquote(quoted)
        if not literal:
            raise GrammarError(f"token {name!r} has an empty literal", f"{where}:{number}")
        return name, re.escape(literal), True
    try:
        re.compile(pattern)
    except re.error as exc:
        raise GrammarError(f"token {name!r}: {exc}", f"{where}:{number}") from None
    return name, pattern, False


def load(path: str | Path) -> Grammar:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise GrammarError(f"cannot read the grammar: {exc.strerror}", str(p)) from None
    return parse_text(text, str(p))
