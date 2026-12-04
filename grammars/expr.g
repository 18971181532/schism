# Arithmetic written the flat, ambiguous way — the way people actually write it
# before a parser generator complains.  Every conflict this grammar produces is
# resolved by the three declarations below, so the table has no open cells.
%start expr

%token NUM  [0-9]+
%token ID   [A-Za-z_][A-Za-z0-9_]*

%left '+' '-'
%left '*' '/'
%right '^'

expr : expr '+' expr
     | expr '-' expr
     | expr '*' expr
     | expr '/' expr
     | expr '^' expr
     | '(' expr ')'
     | NUM
     | ID ;
