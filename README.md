# schism

[![tests](https://github.com/18971181532/schism/actions/workflows/tests.yml/badge.svg)](https://github.com/18971181532/schism/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
![license](https://img.shields.io/badge/license-MIT-blue)

**A parser generator that shows you where the grammar splits.**

Every conflict comes with the shortest input that reaches it, a replay that
proves the input gets there, and a verdict: *ambiguous*, *merge artifact*, or
*not LR(1)*.

---

## "1 conflict" is not a diagnosis

A shift/reduce conflict can mean two completely different things.

Your grammar may genuinely have two readings of the same sentence. The fix is
to rewrite the grammar, or to accept one reading with a precedence rule.

Or your grammar may be perfectly fine, and the LALR construction — which merges
states that share a core — threw away the lookahead that told them apart. The
fix is to stop merging, not to touch the grammar.

Conventional generators print the same line for both:

```
conflict: shift/reduce (state 7, token ELSE)
```

That sentence contains no input, no alternative, and no cause. `schism` answers
the three questions that line leaves open:

| question | answer |
| --- | --- |
| Which input reaches this cell? | a shortest token string, replayed through the table |
| Is the grammar really ambiguous? | two parse trees of one sentence, or a proof that the canonical machine decides |
| If it is not the grammar, what is? | the merge, named cell by cell |

## The three verdicts

| verdict | meaning | how it is established |
| --- | --- | --- |
| **ambiguous** | one sentence, two parse trees, both passing through this cell | enumerating parses of the shortest such sentence |
| **merge artifact** | the canonical LR(1) machine has one action in every state behind the cell | building the unmerged machine and looking |
| **not LR(1)** | the conflict survives without merging | the canonical table, plus a *bounded* search that found no ambiguous sentence |

The third verdict is deliberately weaker than the first two, and the output
says so: no ambiguous sentence was found up to N tokens. An unambiguous grammar
can fail to be LR(1) — `s : a s a | a` is the standard example — and claiming
otherwise would be a guess.

## Install

Python 3.10 or newer. No third-party packages, at runtime or in the tests.

```console
$ git clone https://github.com/18971181532/schism
$ cd schism
$ python -m schism demo
```

Optionally, put the command on your `PATH`:

```console
$ pip install -e .
$ schism --version
schism 1.0.0
```

## A tour

### A grammar that really is ambiguous

`grammars/dangling.g` is the dangling else. `schism check` finds one conflict,
finds the shortest input that reaches it, and then proves the ambiguity with two
trees:

```console
$ schism check grammars/dangling.g
grammars/dangling.g
  4 productions · 4 tokens · 2 nonterminals
  canonical LR(1) 17 states · LALR 10 states · start stmt
  conflicts 1 · resolved 0 · unresolved 1

conflict  state 7 · 'ELSE' · shift/reduce
    shift 8
    reduce 1 (stmt → IF expr THEN stmt)
  witness   IF OTHER THEN OTHER · ELSE
  replay    reached state 7 on ELSE after 4 token(s)
  verdict   ambiguous · 2 parses of IF OTHER THEN IF OTHER THEN OTHER ELSE OTHER
            two parse trees of the same sentence both pass through this cell

1 conflict left unresolved
```

The witness and the sentence are different strings, and that difference is the
point. `IF OTHER THEN OTHER · ELSE` is where the parser cannot decide. It is not
itself ambiguous — the second reading needs an `if` inside an `if`, so the
shortest ambiguous sentence is longer. `schism explain` prints both parses:

```console
$ schism explain grammars/dangling.g
```

### A conflict that is not in the grammar

`grammars/lalr-gap.g` is LR(1) but not LALR(1). Every one of its four sentences
has exactly one parse. Merging two states by core creates two reduce/reduce
conflicts anyway:

```console
$ schism check grammars/lalr-gap.g
grammars/lalr-gap.g
  6 productions · 5 tokens · 3 nonterminals
  canonical LR(1) 14 states · LALR 13 states · start s
  conflicts 2 · resolved 0 · unresolved 2

conflict  state 6 · 'd' · reduce/reduce
    reduce 5 (A → c)
    reduce 6 (B → c)
  witness   a c · d
  replay    reached state 6 on d after 2 token(s)
  verdict   merge artifact · every canonical state behind this cell has a single action; the conflict appears only after merging cores
```

The demo runs the same grammar through both machines:

```
canonical LR(1)   4/4   a c d · a c e · b c d · b c e
merged LALR       2/4   lost a c e, b c d
```

Two sentences disappear, because one merged state cannot tell which `c` it just
read. That is a property of the table, not of the language — and it is exactly
the kind of thing a conflict count cannot tell you.

### A grammar that needs no verdict

Precedence declarations resolve conflicts, and `schism` reports each resolution
instead of hiding it:

```console
$ schism check grammars/expr.g
grammars/expr.g
  8 productions · 9 tokens · 1 nonterminal
  canonical LR(1) 32 states · LALR 17 states · start expr
  conflicts 25 · resolved 25 · unresolved 0

  all conflicts resolved — 9 by associativity, 16 by precedence

the table decides every cell
```

The table that comes out parses, of course:

```console
$ schism parse grammars/expr.g -e "1 + 2 * 3"
── tree ────────────────────────────────────────────────────────────────────
expr
├─ expr
│  └─ NUM '1'
├─ '+'
└─ expr
   ├─ expr
   │  └─ NUM '2'
   ├─ '*'
   └─ expr
      └─ NUM '3'
```

## The grammar file

```
# Directives take the rest of their line verbatim.
%start expr

%token NUM  [0-9]+                  # a regular expression
%token ID   [A-Za-z_][A-Za-z0-9_]*
%token IF   = "if"                  # '=' means: this exact text

%ignore "#[^\n]*"                   # comments; whitespace is always ignored

%left  '+' '-'
%left  '*' '/'
%right '^'

expr : expr '+' expr
     | expr '*' expr
     | '(' expr ')'
     | NUM
     | ID ;
```

A few decisions worth knowing:

- **`=` is not decoration.** `"[^"]*"` is a valid regular expression for a JSON
  string, quotes included, so a quoted pattern cannot mean "literal" on its own.
- **Whitespace is always ignored.** `%ignore` adds comment syntax, not spaces.
- **A production ends at `;` and may span lines.** One statement per line; two
  statements on one line are rejected rather than guessed at.
- **One token name per text.** `%token IF = "if"` plus `'if'` in a production is
  an error, not two terminals that shadow each other.
- **Cycles are rejected.** `a : b ; b : a ;` makes "shortest derivation"
  undefined and an enumerator recurse forever; one check removes both problems.

The loader also rejects undefined symbols, unreachable rules, rules that can
never derive a terminal string, duplicate productions, and bad regular
expressions — all before a table is built.

## Commands

| command | what it does |
| --- | --- |
| `schism check GRAMMAR [--all] [--json] [--max-len N]` | validate, build, classify every conflict |
| `schism table GRAMMAR [--state N] [--json]` | the LALR states, items and actions |
| `schism parse GRAMMAR [FILE\|-] [-e TEXT] [--trace]` | parse, print a tree or a located error |
| `schism explain GRAMMAR [--state N --token T]` | one cell, both actions, both trees |
| `schism emit GRAMMAR -o FILE [--force]` | write a standalone parser |
| `schism demo` | four claims, checked against the machines they describe |
| `schism version` | version |

Exit codes: `0` clean, `1` unresolved conflicts / input rejected, `2` usage or a
grammar that cannot be read.

## How a witness is found

A conflict is a property of a table cell, and a cell is reached by a stack, not
by a string. The search therefore happens on the *canonical* machine, where
every item carries its own lookahead:

1. Nodes are `(state, item)`. The start node is the augmented item in state 0.
2. Two kinds of edges: *closure* (enter a nonterminal, cost 0, reads nothing)
   and *advance* (cross a symbol, cost the length of that symbol's shortest
   terminal derivation).
3. Dijkstra gives, for every item, the shortest terminal string that reaches it
   with that lookahead still valid.
4. For a conflict, take the cheapest completed item (or the cheapest item before
   the shifted token) across every canonical state behind the merged cell.
5. Replay the string through the real table. If the parser does not arrive at
   that state with that token, the witness is reported as unverified — a
   possibility the tests exercise by construction rather than by hope.

Minimality is by construction: any concrete input induces a path in this graph
whose cost is at most its length, so the shortest path is a lower bound and the
string that achieves it is a witness.

## The emitted parser

`schism emit` writes a module with the token patterns, the tables and a small
runtime. It imports `re` and `sys` and nothing else — in particular, not
`schism`:

```console
$ schism emit grammars/expr.g -o calc.py
wrote calc.py · 230 lines · 17 states
$ printf '1 + 2 * (3 - 4)\n' > in.txt
$ python calc.py in.txt
expr
├─ expr
│  └─ NUM '1'
├─ '+'
└─ expr
   ├─ expr
   │  └─ NUM '2'
   ...
```

The generator refuses to emit a parser from a grammar with unresolved
conflicts, because "pick shift" is a choice, not a proof. `--force` makes the
choice explicit and writes a warning into the file's docstring.

## What it does not do

- **No semantic actions.** The parser builds a tree; attaching meaning is the
  caller's job. Generated code with embedded actions would need an interpreter
  for those actions, and that is a different project.
- **LALR(1) is the only output machine.** Canonical LR(1) is built and kept for
  the verdicts, but there is no `--canonical` flag to emit from it. The demo
  shows what it would buy you.
- **The ambiguity search is bounded** (9 tokens by default). The verdict says
  "no ambiguous sentence was found up to N tokens" rather than "unambiguous".
- **Precedence resolves exactly one shape**: one shift against one reduce, with
  a declared level on both sides. Reduce/reduce and three-way cells stay
  conflicts.
- **No error recovery and no incremental parsing.** An error stops at the first
  token that has no action, and says what would have been accepted there.
- **The lexer is regular expressions with maximal munch**, no start states, no
  indentation sensitivity.
- **`A ⇒+ A` is rejected.** Cycles make shortest derivations undefined; the
  loader refuses them instead of picking a convention.

## Numbers

Measured on the repository at `v1.0.0`:

| | |
| --- | --- |
| code | 19 modules, 3,145 lines; largest `cli.py` at 394 |
| tests | 161 tests in 12 modules, 1,325 lines with fixtures |
| grammars | 4 examples: expression, dangling else, LR(1)-not-LALR(1), JSON |
| demo | 4/4 claims hold |
| emitted parser | 230 lines for `expr.g`, no import of `schism` |
| dependencies | none, at runtime and in the tests |
| CI | 3 operating systems × Python 3.10–3.13 |

State counts and conflict counts for the examples, all reproducible with
`schism check`:

| grammar | canonical LR(1) | LALR(1) | conflicts | unresolved |
| --- | --- | --- | --- | --- |
| `expr.g` | 32 | 17 | 25 | 0 (9 associativity, 16 precedence) |
| `dangling.g` | 17 | 10 | 1 | 1 (ambiguous) |
| `lalr-gap.g` | 14 | 13 | 2 | 2 (merge artifacts) |
| `json.g` | 56 | 26 | 0 | 0 |

## Layout

```
schism/
├─ schism/
│  ├─ dsl.py          the .g format: directives, quoting, productions
│  ├─ grammar.py      the model: symbols, FIRST, shortest derivations, checks
│  ├─ errors.py       four errors, each carrying a location
│  ├─ lexer.py        maximal munch, positions, ignored patterns
│  ├─ automaton.py    canonical LR(1) items, then the merge by core
│  ├─ table.py        action cells, conflict resolution, the canonical count
│  ├─ witness.py      Dijkstra over items, then replay
│  ├─ forest.py       Earley recognition and memoised tree enumeration
│  ├─ verdict.py      ambiguous / merge artifact / not LR(1)
│  ├─ tree.py         the node type every stage shares
│  ├─ parse.py        the runtime: shift, reduce, accept, located errors
│  ├─ emit.py         a standalone parser, tables included
│  ├─ render.py       trees, columns, the conflict block
│  ├─ ink.py          colour, when something is looking
│  ├─ pipeline.py     load a grammar and build what follows from it
│  ├─ cli.py          seven verbs
│  ├─ demo.py         four claims
│  ├─ __init__.py     the public surface, and the version
│  └─ __main__.py     python -m schism
├─ grammars/          the four example grammars
├─ tests/             161 tests, fixtures in support.py
├─ docs/              architecture.svg
├─ run_tests.py       unittest, no pytest required
├─ pyproject.toml
└─ .github/workflows/tests.yml
```

## Tests

```console
$ python run_tests.py -q
Ran 161 tests in 11.5s
OK
```

The suite exercises the format's rejections, the LR(1)/LALR state counts, every
conflict in the four grammars, witness minimality and replay, the ambiguity
verdict and its bound, parse errors, the emitted module in a fresh namespace,
and every command as a subprocess — including the exit code and the absence of
escape codes when colour is off.

## License

MIT. See [LICENSE](LICENSE).
