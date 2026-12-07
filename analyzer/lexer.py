from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    type: str
    value: str
    line: int
    column: int


KEYWORDS = {
    "_Alignas",
    "_Alignof",
    "_Atomic",
    "_Bool",
    "_Complex",
    "_Generic",
    "_Imaginary",
    "_Noreturn",
    "_Static_assert",
    "_Thread_local",
    "auto",
    "break",
    "case",
    "char",
    "const",
    "continue",
    "default",
    "double",
    "do",
    "else",
    "enum",
    "extern",
    "float",
    "for",
    "goto",
    "if",
    "inline",
    "int",
    "long",
    "register",
    "restrict",
    "return",
    "short",
    "signed",
    "sizeof",
    "static",
    "struct",
    "switch",
    "typedef",
    "union",
    "unsigned",
    "void",
    "volatile",
    "while",
}

_THREE_CHARACTER_OPERATORS = {"<<=", ">>="}
_TWO_CHARACTER_OPERATORS = {
    "++", "--", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=",
    "&&", "||", "<<", ">>", "&=", "|=", "^=", "->",
}
_ONE_CHARACTER_OPERATORS = set("+-*/%=<>!&|^~?:.")
_PUNCTUATION = set("(){}[],;")
_ESCAPES = {"'", '"', "?", "\\", "a", "b", "f", "n", "r", "t", "v", "0"}


def tokenize(source: str) -> tuple[list[Token], list[dict[str, object]]]:
    tokens: list[Token] = []
    errors: list[dict[str, object]] = []
    index = 0
    line = 1
    column = 1
    length = len(source)

    def advance() -> str:
        nonlocal index, line, column
        char = source[index]
        if char == "\r":
            index += 1
            if index < length and source[index] == "\n":
                index += 1
            line += 1
            column = 1
            return "\n"
        index += 1
        if char == "\n":
            line += 1
            column = 1
        else:
            column += 1
        return char

    def report(message: str, suggestion: str, start_line: int, start_column: int) -> None:
        errors.append(
            {
                "phase": "Lexical",
                "severity": "error",
                "line": start_line,
                "column": start_column,
                "message": message,
                "explanation": "The lexer could not interpret this source text as a valid token.",
                "suggestion": suggestion,
            }
        )

    while index < length:
        char = source[index]
        if char in " \t\f\v":
            advance()
            continue
        if char in "\r\n":
            advance()
            continue

        start = index
        start_line = line
        start_column = column

        if source.startswith("//", index):
            while index < length and source[index] not in "\r\n":
                advance()
            continue

        if source.startswith("/*", index):
            advance()
            advance()
            closed = False
            while index < length:
                if source.startswith("*/", index):
                    advance()
                    advance()
                    closed = True
                    break
                advance()
            if not closed:
                report(
                    "Unterminated block comment.",
                    "Add '*/' to close the block comment.",
                    start_line,
                    start_column,
                )
                tokens.append(Token("ERROR", source[start:index], start_line, start_column))
            continue

        if char.isalpha() or char == "_":
            advance()
            while index < length and (source[index].isalnum() or source[index] == "_"):
                advance()
            value = source[start:index]
            token_type = "KEYWORD" if value in KEYWORDS else "IDENTIFIER"
            tokens.append(Token(token_type, value, start_line, start_column))
            continue

        if char.isdigit() or (char == "." and index + 1 < length and source[index + 1].isdigit()):
            is_float = char == "."
            if char != ".":
                while index < length and source[index].isdigit():
                    advance()
                if index < length and source[index] == ".":
                    is_float = True
                    advance()
                    while index < length and source[index].isdigit():
                        advance()
            else:
                advance()
                while index < length and source[index].isdigit():
                    advance()

            malformed = False
            if index < length and source[index] in "eE":
                is_float = True
                advance()
                if index < length and source[index] in "+-":
                    advance()
                exponent_start = index
                while index < length and source[index].isdigit():
                    advance()
                malformed = index == exponent_start

            if index < length and (source[index].isalpha() or source[index] == "_"):
                malformed = True
                while index < length and (source[index].isalnum() or source[index] == "_"):
                    advance()

            value = source[start:index]
            if malformed:
                report(
                    f"Malformed numeric constant '{value}'.",
                    "Use a decimal integer or a floating-point constant with valid digits.",
                    start_line,
                    start_column,
                )
                tokens.append(Token("ERROR", value, start_line, start_column))
            else:
                tokens.append(Token("FLOAT" if is_float else "INTEGER", value, start_line, start_column))
            continue

        if char in "\"'":
            quote = char
            advance()
            valid = True
            closed = False
            character_count = 0
            while index < length:
                current = source[index]
                if current == quote:
                    advance()
                    closed = True
                    break
                if current in "\r\n":
                    valid = False
                    break
                if current == "\\":
                    advance()
                    if index >= length or source[index] in "\r\n":
                        valid = False
                        break
                    escaped = advance()
                    if escaped in "01234567":
                        for _ in range(2):
                            if index < length and source[index] in "01234567":
                                advance()
                    elif escaped == "x":
                        hex_start = index
                        while index < length and source[index] in "0123456789abcdefABCDEF":
                            advance()
                        if index == hex_start:
                            valid = False
                    elif escaped not in _ESCAPES:
                        valid = False
                    character_count += 1
                    continue
                advance()
                character_count += 1

            value = source[start:index]
            if not closed or not valid or (quote == "'" and character_count != 1):
                if not closed:
                    message = "Unterminated string literal." if quote == '"' else "Unterminated character literal."
                elif quote == "'" and character_count != 1:
                    message = "A character constant must contain exactly one character."
                else:
                    message = "Invalid escape sequence in literal."
                expected = "a single character" if quote == "'" else "a closing quote"
                report(
                    message,
                    f"Correct the literal and provide {expected}.",
                    start_line,
                    start_column,
                )
                tokens.append(Token("ERROR", value, start_line, start_column))
            else:
                token_type = "STRING" if quote == '"' else "CHARACTER"
                tokens.append(Token(token_type, value, start_line, start_column))
            continue

        operator = next(
            (
                candidate
                for candidate in (source[index : index + 3], source[index : index + 2])
                if candidate in _THREE_CHARACTER_OPERATORS | _TWO_CHARACTER_OPERATORS
            ),
            None,
        )
        if operator:
            for _ in operator:
                advance()
            tokens.append(Token("OPERATOR", operator, start_line, start_column))
            continue

        if char in _ONE_CHARACTER_OPERATORS:
            advance()
            tokens.append(Token("OPERATOR", char, start_line, start_column))
            continue

        if char in _PUNCTUATION:
            advance()
            tokens.append(Token("PUNCTUATION", char, start_line, start_column))
            continue

        advance()
        report(
            f"Invalid character '{char}'.",
            "Remove it or replace it with a supported C token.",
            start_line,
            start_column,
        )
        tokens.append(Token("ERROR", char, start_line, start_column))

    tokens.append(Token("EOF", "", line, column))
    return tokens, errors
