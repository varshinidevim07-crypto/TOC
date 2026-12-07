from analyzer.lexer import Token


_TYPES = {"char", "double", "float", "int", "void"}
_ASSIGNMENT_OPERATORS = {"=", "+=", "-=", "*=", "/=", "%="}
_BINARY_PRECEDENCE = {
    "||": 2,
    "&&": 3,
    "==": 4,
    "!=": 4,
    "<": 5,
    ">": 5,
    "<=": 5,
    ">=": 5,
    "+": 6,
    "-": 6,
    "*": 7,
    "/": 7,
    "%": 7,
}


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.index = 0
        self.errors: list[dict[str, object]] = []

    def current(self) -> Token:
        return self.tokens[min(self.index, len(self.tokens) - 1)]

    def peek(self, offset: int = 1) -> Token:
        return self.tokens[min(self.index + offset, len(self.tokens) - 1)]

    def take(self) -> Token:
        token = self.current()
        if token.type != "EOF":
            self.index += 1
        return token

    def match(self, value: str) -> Token | None:
        if self.current().value == value:
            return self.take()
        return None

    def expect(self, value: str, message: str | None = None) -> Token | None:
        token = self.match(value)
        if token:
            return token
        current = self.current()
        found = current.value or "end of file"
        self.error(
            current,
            message or f"Expected '{value}', found '{found}'.",
            f"Insert '{value}' at this location.",
        )
        return None

    def error(self, token: Token, message: str, suggestion: str) -> None:
        self.errors.append(
            {
                "phase": "Syntax",
                "severity": "error",
                "line": token.line,
                "column": token.column,
                "message": message,
                "explanation": "The token sequence does not match the supported C grammar.",
                "suggestion": suggestion,
            }
        )

    @staticmethod
    def node(kind: str, token: Token, **values: object) -> dict[str, object]:
        return {"kind": kind, "line": token.line, "column": token.column, **values}

    def parse(self) -> list[dict[str, object]]:
        items: list[dict[str, object]] = []
        while self.current().type != "EOF":
            start = self.index
            if self.current().value in _TYPES:
                items.extend(self.parse_external_declaration())
            else:
                token = self.current()
                if token.type == "KEYWORD":
                    message = f"C keyword '{token.value}' is not supported in this subset."
                    suggestion = "Use a supported declaration or function definition."
                else:
                    message = f"Expected a declaration or function definition, found '{token.value}'."
                    suggestion = "Start a top-level declaration with a supported type such as int or float."
                self.error(
                    token,
                    message,
                    suggestion,
                )
                self.synchronize_external()
            if self.index == start:
                self.take()
        return items

    def parse_external_declaration(self) -> list[dict[str, object]]:
        type_token = self.take()
        name = self.current()
        if name.type != "IDENTIFIER":
            if name.value in {"*", "&"}:
                self.error(
                    name,
                    "Pointer declarators are not supported.",
                    "Use a scalar declaration in this C subset.",
                )
                self.synchronize_external()
                return []
            self.error(name, "Expected an identifier after the type.", "Add a variable or function name.")
            self.synchronize_external()
            return []
        self.take()

        if self.match("("):
            parameters = self.parse_parameters()
            self.expect(")", "Expected ')' after function parameters.")
            if self.match(";"):
                return [
                    self.node(
                        "function",
                        type_token,
                        name=name.value,
                        return_type=type_token.value,
                        parameters=parameters,
                        body=None,
                    )
                ]
            if self.current().value != "{":
                self.error(
                    self.current(),
                    "Expected a function body or ';' after the function declarator.",
                    "Add a function body enclosed in braces or terminate the declaration with ';'.",
                )
                self.synchronize_external()
                return []
            body = self.parse_block()
            return [
                self.node(
                    "function",
                    type_token,
                    name=name.value,
                    return_type=type_token.value,
                    parameters=parameters,
                    body=body,
                )
            ]

        declarations = self.parse_declarators(type_token, name, consume_semicolon=True)
        return declarations

    def parse_parameters(self) -> list[dict[str, object]]:
        parameters: list[dict[str, object]] = []
        if self.current().value == ")" or (
            self.current().value == "void" and self.peek().value == ")"
        ):
            if self.current().value == "void":
                self.take()
            return parameters

        while self.current().type != "EOF" and self.current().value != ")":
            start = self.index
            type_token = self.current()
            if type_token.value not in _TYPES:
                self.error(type_token, "Expected a parameter type.", "Add a supported type and parameter name.")
                self.synchronize_parameter()
            else:
                self.take()
                name = self.current()
                if name.type != "IDENTIFIER":
                    if name.value in {"*", "&"}:
                        self.error(
                            name,
                            "Pointer parameters are not supported.",
                            "Use a scalar parameter in this C subset.",
                        )
                    else:
                        self.error(name, "Expected a parameter name.", "Name the function parameter.")
                    self.synchronize_parameter()
                else:
                    self.take()
                    parameters.append(
                        self.node("parameter", type_token, name=name.value, type=type_token.value)
                    )
                    if self.current().value == "[":
                        self.error(
                            self.current(),
                            "Array parameters are not supported.",
                            "Pass a scalar parameter in this C subset.",
                        )
                        parameters.pop()
                        self.synchronize_parameter()
            if not self.match(","):
                break
            if self.index == start:
                self.take()
        return parameters

    def parse_declarators(
        self, type_token: Token, first_name: Token, consume_semicolon: bool
    ) -> list[dict[str, object]]:
        declarations = [self.parse_declarator(type_token, first_name)]
        if self.reject_array_declarator(consume_semicolon):
            return []
        while self.match(","):
            name = self.current()
            if name.type != "IDENTIFIER":
                self.error(name, "Expected a variable name after ','.", "Add an identifier to the declaration.")
                break
            self.take()
            declarations.append(self.parse_declarator(type_token, name))
            if self.reject_array_declarator(consume_semicolon):
                declarations.pop()
                return declarations
        if consume_semicolon:
            self.expect(";", "Missing semicolon after declaration.")
        return declarations

    def reject_array_declarator(self, consume_semicolon: bool) -> bool:
        if self.current().value != "[":
            return False
        self.error(
            self.current(),
            "Array declarators are not supported.",
            "Declare a scalar variable in this C subset.",
        )
        while self.current().type != "EOF" and self.current().value not in {";", "}"}:
            self.take()
        if consume_semicolon:
            self.match(";")
        return True

    def parse_declarator(self, type_token: Token, name: Token) -> dict[str, object]:
        initializer = None
        if self.match("="):
            initializer = self.parse_expression()
        return self.node(
            "declaration",
            name,
            name=name.value,
            type=type_token.value,
            initializer=initializer,
        )

    def parse_block(self) -> dict[str, object]:
        opening = self.expect("{")
        if opening is None:
            return self.node("block", self.current(), statements=[])

        statements: list[dict[str, object]] = []
        while self.current().type != "EOF" and self.current().value != "}":
            start = self.index
            statement = self.parse_statement()
            if statement is not None:
                statements.append(statement)
            if self.index == start:
                self.synchronize_statement()
        self.expect("}", "Missing closing brace for this block.")
        return self.node("block", opening, statements=statements)

    def parse_statement(self) -> dict[str, object] | None:
        current = self.current()
        if current.value == "{":
            return self.parse_block()
        if current.value in _TYPES - {"void"}:
            type_token = self.take()
            name = self.current()
            if name.type != "IDENTIFIER":
                if name.value in {"*", "&"}:
                    self.error(
                        name,
                        "Pointer declarators are not supported.",
                        "Use a scalar declaration in this C subset.",
                    )
                else:
                    self.error(name, "Expected a variable name after the type.", "Add a variable name.")
                return None
            self.take()
            declarations = self.parse_declarators(type_token, name, consume_semicolon=True)
            return self.node("declaration_group", type_token, declarations=declarations)
        if current.value == "if":
            return self.parse_if()
        if current.value == "while":
            return self.parse_while()
        if current.value == "for":
            return self.parse_for()
        if current.value == "return":
            return self.parse_return()
        if current.value == ";":
            return self.node("empty", self.take())
        if current.value == "}":
            return None
        if current.type == "EOF":
            return None
        if current.type == "KEYWORD":
            self.error(
                current,
                f"C keyword '{current.value}' is not supported in this subset.",
                "Rewrite this statement using a supported declaration, expression, or control-flow statement.",
            )
            self.synchronize_statement()
            return None

        expression = self.parse_expression()
        self.expect(";", "Missing semicolon after statement.")
        return self.node("expression_statement", current, expression=expression)

    def parse_if(self) -> dict[str, object]:
        token = self.take()
        self.expect("(", "Expected '(' after 'if'.")
        condition = self.parse_expression()
        self.expect(")", "Expected ')' after the if condition.")
        then_branch = self.parse_statement()
        if then_branch is None:
            self.error(self.current(), "Expected a statement after the if condition.", "Add a statement or an empty ';' statement.")
        else_branch = None
        if self.match("else"):
            else_branch = self.parse_statement()
            if else_branch is None:
                self.error(self.current(), "Expected a statement after 'else'.", "Add a statement or an empty ';' statement.")
        return self.node(
            "if",
            token,
            condition=condition,
            then_branch=then_branch,
            else_branch=else_branch,
        )

    def parse_while(self) -> dict[str, object]:
        token = self.take()
        self.expect("(", "Expected '(' after 'while'.")
        condition = self.parse_expression()
        self.expect(")", "Expected ')' after the while condition.")
        body = self.parse_statement()
        if body is None:
            self.error(self.current(), "Expected a statement after the while condition.", "Add a statement or an empty ';' statement.")
        return self.node("while", token, condition=condition, body=body)

    def parse_for(self) -> dict[str, object]:
        token = self.take()
        self.expect("(", "Expected '(' after 'for'.")
        initializer: dict[str, object] | None = None
        if self.current().value in _TYPES - {"void"}:
            type_token = self.take()
            name = self.current()
            if name.type != "IDENTIFIER":
                self.error(name, "Expected a variable name in the for initializer.", "Add a loop variable.")
                initializer = None
            else:
                self.take()
                declarations = self.parse_declarators(type_token, name, consume_semicolon=True)
                initializer = self.node("declaration_group", type_token, declarations=declarations)
        elif self.current().value == ";":
            self.take()
        else:
            initializer_token = self.current()
            expression = self.parse_expression()
            initializer = self.node("expression_statement", initializer_token, expression=expression)
            self.expect(";", "Expected ';' after the for initializer.")

        condition = None
        if self.current().value != ";":
            condition = self.parse_expression()
        self.expect(";", "Expected ';' after the for condition.")

        update = None
        if self.current().value != ")":
            update = self.parse_expression()
        self.expect(")", "Expected ')' after the for clauses.")
        body = self.parse_statement()
        if body is None:
            self.error(self.current(), "Expected a statement after the for clauses.", "Add a statement or an empty ';' statement.")
        return self.node(
            "for",
            token,
            initializer=initializer,
            condition=condition,
            update=update,
            body=body,
        )

    def parse_return(self) -> dict[str, object]:
        token = self.take()
        expression = None if self.current().value == ";" else self.parse_expression()
        self.expect(";", "Missing semicolon after return.")
        return self.node("return", token, expression=expression)

    def parse_expression(self, minimum_precedence: int = 1) -> dict[str, object]:
        token = self.current()
        if token.type == "ERROR":
            self.recover_invalid_expression()
            return self.node("error", token)

        if token.value in {"+", "-", "!", "~", "++", "--"}:
            operator = self.take()
            operand = self.parse_expression(8)
            left = self.node("unary", operator, operator=operator.value, operand=operand, postfix=False)
        else:
            left = self.parse_primary()

        while True:
            current = self.current()
            if current.type == "ERROR":
                self.recover_invalid_expression()
                break
            if current.value == "(":
                if 9 < minimum_precedence:
                    break
                self.take()
                arguments: list[dict[str, object]] = []
                if self.current().value != ")":
                    while True:
                        arguments.append(self.parse_expression())
                        if not self.match(","):
                            break
                self.expect(")", "Expected ')' after function arguments.")
                left = self.node("call", current, callee=left, arguments=arguments)
                continue
            if current.value in {"++", "--"}:
                if 9 < minimum_precedence:
                    break
                operator = self.take()
                left = self.node(
                    "unary", operator, operator=operator.value, operand=left, postfix=True
                )
                continue

            if current.value in _ASSIGNMENT_OPERATORS:
                precedence = 1
                if precedence < minimum_precedence:
                    break
                operator = self.take()
                right = self.parse_expression(precedence)
                left = self.node("assignment", operator, operator=operator.value, target=left, value=right)
                continue

            precedence = _BINARY_PRECEDENCE.get(current.value, 0)
            if precedence < minimum_precedence or precedence == 0:
                break
            operator = self.take()
            right = self.parse_expression(precedence + 1)
            left = self.node("binary", operator, operator=operator.value, left=left, right=right)
        return left

    def parse_primary(self) -> dict[str, object]:
        token = self.current()
        if token.value == "(":
            self.take()
            expression = self.parse_expression()
            self.expect(")", "Expected ')' after the expression.")
            return expression
        if token.type in {"INTEGER", "FLOAT", "STRING", "CHARACTER"}:
            self.take()
            return self.node("literal", token, value=token.value, literal_type=token.type)
        if token.type == "IDENTIFIER":
            self.take()
            return self.node("variable", token, name=token.value)
        if token.type == "KEYWORD":
            self.error(
                token,
                f"C keyword '{token.value}' is not supported in this subset.",
                "Replace it with a supported C expression.",
            )
            self.take()
            return self.node("error", token)
        self.error(
            token,
            "Expected an expression.",
            "Provide a constant, declared variable, function call, or parenthesized expression.",
        )
        if token.type != "EOF" and token.value not in {";", ")", "}", ","}:
            self.take()
        return self.node("error", token)

    def recover_invalid_expression(self) -> None:
        while self.current().type != "EOF" and self.current().value not in {";", ")", "}", ","}:
            self.take()

    def synchronize_statement(self) -> None:
        while self.current().type != "EOF" and self.current().value not in {";", "}"}:
            self.take()
        if self.current().value == ";":
            self.take()

    def synchronize_parameter(self) -> None:
        while self.current().type != "EOF" and self.current().value not in {",", ")"}:
            self.take()

    def synchronize_external(self) -> None:
        while self.current().type != "EOF" and self.current().value not in {";", "}"}:
            self.take()
        if self.current().value == ";":
            self.take()
