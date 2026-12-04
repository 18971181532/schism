"""schism — a parser generator that shows you where the grammar splits."""

from .errors import AutomatonError, GrammarError, LexError, ParseError, SchismError
from .dsl import load, parse_text
from .grammar import Grammar, Production, TokenSpec
from .parse import Parser
from .pipeline import Project
from .table import Table
from .verdict import Verdict

__version__ = "1.0.0"

__all__ = [
    "AutomatonError",
    "Grammar",
    "GrammarError",
    "LexError",
    "ParseError",
    "Parser",
    "Production",
    "Project",
    "SchismError",
    "Table",
    "TokenSpec",
    "Verdict",
    "load",
    "parse_text",
]
