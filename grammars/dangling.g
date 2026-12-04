# The dangling else.  One shift/reduce conflict, and a real ambiguity.
%start stmt

%token IF    = "if"
%token THEN  = "then"
%token ELSE  = "else"
%token OTHER [a-z]+

stmt : IF expr THEN stmt
     | IF expr THEN stmt ELSE stmt
     | OTHER ;

expr : OTHER ;
