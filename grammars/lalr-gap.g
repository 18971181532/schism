# LR(1) but not LALR(1): every sentence has exactly one parse, and the
# canonical machine decides all four of them.  Merging states by core loses
# the lookahead distinction, and the conflict that appears is not in the
# grammar — it is in the table construction.
%start s

%token a = "a"
%token b = "b"
%token c = "c"
%token d = "d"
%token e = "e"

s : a A d
  | b A e
  | a B e
  | b B d ;

A : c ;
B : c ;
