# A JSON subset, used to show that an ordinary grammar needs no fuss.
%start value

%token STRING  "[^"]*"
%token NUMBER  -?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][-+]?[0-9]+)?
%token TRUE    = "true"
%token FALSE   = "false"
%token NULL    = "null"

value    : object | array | STRING | NUMBER | TRUE | FALSE | NULL ;
object   : '{' '}' | '{' members '}' ;
members  : pair | members ',' pair ;
pair     : STRING ':' value ;
array    : '[' ']' | '[' elements ']' ;
elements : value | elements ',' value ;
