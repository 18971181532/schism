"""Shared fixtures: four grammars and a few ways to build them."""

from __future__ import annotations

from schism.dsl import parse_text
from schism.grammar import Grammar
from schism.parse import Parser
from schism.pipeline import Project
from schism.tree import Node

EXPR = """
%start expr
%token NUM  [0-9]+
%token ID   [A-Za-z_][A-Za-z0-9_]*
%left '+' '-'
%left '*' '/'
%right '^'
expr : expr '+' expr | expr '-' expr | expr '*' expr
     | expr '/' expr | expr '^' expr
     | '(' expr ')' | NUM | ID ;
"""

DANGLING = """
%start stmt
%token IF    = "if"
%token THEN  = "then"
%token ELSE  = "else"
%token OTHER [a-z]+
stmt : IF expr THEN stmt
     | IF expr THEN stmt ELSE stmt
     | OTHER ;
expr : OTHER ;
"""

GAP = """
%start s
%token a = "a"
%token b = "b"
%token c = "c"
%token d = "d"
%token e = "e"
s : a A d | b A e | a B e | b B d ;
A : c ;
B : c ;
"""

JSON = """
%start value
%token STRING  "[^"]*"
%token NUMBER  -?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][-+]?[0-9]+)?
%token TRUE    = "true"
%token FALSE   = "false"
%token NULL    = "null"
value    : object | array | STRING | NUMBER | TRUE | FALSE | NULL ;
object   : '{' '}' | '{' members '}' ;
members  : pair | members ',' pair ;
pair     : STRING ':' value ;
array    : '[' ']' | '[' elements ']' ;
elements : value | elements ',' value ;
"""

NULLABLE = """
%start s
%token X = "x"
%token Y = "y"
s : a b ;
a : | X ;
b : Y | ;
"""

NONASSOC = """
%start e
%token N [0-9]+
%nonassoc '<'
e : e '<' e | N ;
"""


def grammar(text: str, where: str = "test.g") -> Grammar:
    return parse_text(text, where)


def project(text: str, where: str = "test.g") -> Project:
    return Project.from_grammar(grammar(text, where))


def parse(text: str, source: str) -> Node:
    grammar_ = grammar(source)
    built = Project.from_grammar(grammar_)
    return Parser(grammar_, built.table).parse(text)


def tokens_of(source: str, text: str):
    grammar_ = grammar(source)
    built = Project.from_grammar(grammar_)
    return Parser(grammar_, built.table).lexer.tokens(text)


def contains(node: Node, symbol: str) -> bool:
    return any(item.symbol == symbol for item in node.walk())
