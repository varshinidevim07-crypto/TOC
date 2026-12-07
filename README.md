# Smart Code Analyzer and Debugging Assistant

A web-based, educational C analyzer built with Flask and plain HTML, CSS, and JavaScript. Source entered in the editor is sent to the backend for lexical, syntax, and semantic analysis; results are returned without a page reload.

## Run on Windows

Open the project folder in VS Code, then run these commands in its PowerShell terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. If PowerShell blocks activation, use Command Prompt instead:

```bat
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python app.py
```

Python 3.10 or later is required. To run the analyzer tests:

```powershell
python -m unittest discover -s tests -v
```

## Supported C subset

The parser accepts scalar `int`, `float`, `double`, `char`, and `void` types; global and local variable declarations; initialization and assignment (including compound assignment); arithmetic, comparison, equality, and logical expressions; unary operators and increment/decrement; function declarations, prototypes, definitions, parameters, calls, and returns; nested blocks; and `if`/`else`, `while`, and `for` statements. It recognizes decimal integer/floating constants, string and character literals, comments, and whitespace.

Semantic checks include scoped declarations, duplicate names, undeclared variables and functions, compatible assignments/initializers/arguments/returns, function argument counts, and invalid return statements. Unused local variables are reported as warnings. Diagnostics include source locations, explanations, and corrections.

This is an intermediate educational subset, not a complete C compiler. It intentionally does not implement preprocessing directives/macros, pointers or pointer declarators, arrays, structs/unions/enums, typedefs, storage/type qualifiers, casts, bitwise operators, the conditional (`?:`) operator, comma expressions, `switch`, `do`/`while`, `break`/`continue`, function pointers, hexadecimal constants, or numeric suffixes. Unsupported syntax is diagnosed rather than analyzed as if it were valid. The app does not compile or execute submitted C code.
