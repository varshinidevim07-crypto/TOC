from typing import Any


_NUMERIC_TYPES = {"char", "double", "float", "int"}


class SemanticAnalyzer:
    def __init__(self) -> None:
        self.errors: list[dict[str, object]] = []
        self.warnings: list[dict[str, object]] = []
        self.scopes: list[dict[str, dict[str, Any]]] = []
        self.scope_labels: list[str] = []
        self.symbols: list[dict[str, object]] = []
        self.functions: dict[str, dict[str, Any]] = {}
        self.visible_functions: dict[str, dict[str, Any]] = {}
        self.current_function: dict[str, Any] | None = None
        self.block_number = 0

    def analyze(
        self, program: list[dict[str, Any]]
    ) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
        self.errors = []
        self.warnings = []
        self.symbols = []
        self.functions = {}
        self.visible_functions = {}
        self.current_function = None
        self.block_number = 0
        self.scopes = [{}]
        self.scope_labels = ["global"]

        for item in program:
            if item["kind"] == "function":
                self._register_function(item)

        for item in program:
            if item["kind"] == "function":
                function = self.functions.get(item["name"])
                if function is not None:
                    self.visible_functions[item["name"]] = function
                self._analyze_function(item)
            else:
                self._analyze_node(item)

        return self.errors, self.warnings, self.symbols

    def _diagnostic(
        self,
        node: dict[str, Any],
        message: str,
        explanation: str,
        suggestion: str,
    ) -> None:
        self.errors.append(
            {
                "phase": "Semantic",
                "severity": "error",
                "line": node.get("line", 1),
                "column": node.get("column", 1),
                "message": message,
                "explanation": explanation,
                "suggestion": suggestion,
            }
        )

    def _warning(
        self,
        node: dict[str, Any],
        message: str,
        explanation: str,
        suggestion: str,
    ) -> None:
        self.warnings.append(
            {
                "phase": "Semantic",
                "severity": "warning",
                "line": node.get("line", 1),
                "column": node.get("column", 1),
                "message": message,
                "explanation": explanation,
                "suggestion": suggestion,
            }
        )

    def _register_function(self, node: dict[str, Any]) -> None:
        name = node["name"]
        signature = tuple(parameter["type"] for parameter in node["parameters"])
        existing = self.functions.get(name)
        if existing:
            if existing["return_type"] != node["return_type"] or existing["parameters"] != signature:
                self._diagnostic(
                    node,
                    f"Function '{name}' is declared with an inconsistent signature.",
                    "All declarations and definitions of a function must use the same return and parameter types.",
                    f"Make this declaration match the existing signature for '{name}'.",
                )
            elif node["body"] is not None and existing["defined"]:
                self._diagnostic(
                    node,
                    f"Function '{name}' is defined more than once.",
                    "A function can have multiple compatible declarations but only one definition.",
                    "Keep one function body and remove the duplicate definition.",
                )
            elif node["body"] is not None:
                existing["defined"] = True
                existing["definition_node"] = node
            return

        if name in self.scopes[0]:
            self._diagnostic(
                node,
                f"'{name}' is already declared as a global variable.",
                "Functions and global variables share the same identifier namespace in this subset.",
                "Rename either the function or the global variable.",
            )
            return

        function = {
            "return_type": node["return_type"],
            "parameters": signature,
            "defined": node["body"] is not None,
            "definition_node": node if node["body"] is not None else None,
        }
        self.functions[name] = function
        self.scopes[0][name] = {"kind": "function", "type": node["return_type"]}
        self.symbols.append(
            {
                "name": name,
                "type": f"function -> {node['return_type']}",
                "scope": "global",
                "line": node["line"],
                "kind": "function",
                "parameters": ", ".join(signature) if signature else "none",
            }
        )

    def _analyze_function(self, node: dict[str, Any]) -> None:
        function = self.functions.get(node["name"])
        if function is None or node["body"] is None:
            return

        self.current_function = {"return_type": node["return_type"]}
        function_scope = f"function:{node['name']}"
        self._push_scope(function_scope)
        for parameter in node["parameters"]:
            self._declare(parameter["name"], parameter["type"], parameter)
        self._analyze_block(node["body"], create_scope=False)
        self._pop_scope()
        self.current_function = None

    def _push_scope(self, label: str | None = None) -> None:
        self.scopes.append({})
        if label is None:
            self.block_number += 1
            label = f"{self.scope_labels[-1]}/block:{self.block_number}"
        self.scope_labels.append(label)

    def _pop_scope(self) -> None:
        scope = self.scopes.pop()
        label = self.scope_labels.pop()
        if label == "global":
            return
        for name, entry in scope.items():
            if entry["kind"] == "variable" and not entry["parameter"] and not entry["used"]:
                node = entry["node"]
                self._warning(
                    node,
                    f"Variable '{name}' is declared but never read.",
                    "The variable is assigned or declared but its value is not used.",
                    f"Use '{name}' or remove the unused declaration.",
                )

    def _declare(self, name: str, type_name: str, node: dict[str, Any]) -> bool:
        current_scope = self.scopes[-1]
        if name in current_scope:
            self._diagnostic(
                node,
                f"Variable '{name}' is already declared in this scope.",
                "A declaration with this name already exists in the current scope.",
                "Rename the variable or remove the duplicate declaration.",
            )
            return False
        current_scope[name] = {
            "kind": "variable",
            "type": type_name,
            "used": False,
            "parameter": node.get("kind") == "parameter",
            "node": node,
        }
        self.symbols.append(
            {
                "name": name,
                "type": type_name,
                "scope": self.scope_labels[-1],
                "line": node["line"],
                "kind": "variable",
            }
        )
        return True

    def _lookup_variable(
        self, name: str, node: dict[str, Any], read: bool = True
    ) -> dict[str, Any] | None:
        for scope in reversed(self.scopes):
            entry = scope.get(name)
            if entry:
                if entry["kind"] == "variable":
                    if read:
                        entry["used"] = True
                    return entry
                self._diagnostic(
                    node,
                    f"Function '{name}' cannot be used as a variable.",
                    "This identifier names a function, not an object.",
                    "Call the function with parentheses or use a variable name.",
                )
                return None
        self._diagnostic(
            node,
            f"Variable '{name}' is not declared.",
            "No declaration for this variable is visible in the current scope.",
            f"Declare '{name}' before using it, or correct the spelling.",
        )
        return None

    def _analyze_node(self, node: dict[str, Any] | None) -> None:
        if node is None:
            return
        kind = node["kind"]
        if kind == "declaration":
            self._analyze_declaration(node)
        elif kind == "declaration_group":
            for declaration in node["declarations"]:
                self._analyze_declaration(declaration)
        elif kind == "block":
            self._analyze_block(node)
        elif kind == "expression_statement":
            self._expression_type(node["expression"])
        elif kind == "if":
            self._check_condition(node["condition"], "if")
            self._analyze_node(node["then_branch"])
            self._analyze_node(node["else_branch"])
        elif kind == "while":
            self._check_condition(node["condition"], "while")
            self._analyze_node(node["body"])
        elif kind == "for":
            self._push_scope()
            self._analyze_node(node["initializer"])
            if node["condition"] is not None:
                self._check_condition(node["condition"], "for")
            if node["update"] is not None:
                self._expression_type(node["update"])
            self._analyze_node(node["body"])
            self._pop_scope()
        elif kind == "return":
            self._analyze_return(node)

    def _analyze_block(self, node: dict[str, Any], create_scope: bool = True) -> None:
        if create_scope:
            self._push_scope()
        for statement in node["statements"]:
            self._analyze_node(statement)
        if create_scope:
            self._pop_scope()

    def _analyze_declaration(self, node: dict[str, Any]) -> None:
        name = node["name"]
        declared_type = node["type"]
        if declared_type == "void":
            self._diagnostic(
                node,
                f"Variable '{name}' cannot have type void.",
                "The void type represents the absence of a value and cannot be used for an object.",
                "Choose a value type such as int, float, double, or char.",
            )
        self._declare(name, declared_type, node)
        initializer = node["initializer"]
        if initializer is not None:
            actual_type = self._expression_type(initializer)
            self._check_assignment_type(declared_type, actual_type, initializer, f"initializer for '{name}'")

    def _analyze_return(self, node: dict[str, Any]) -> None:
        expression = node["expression"]
        if self.current_function is None:
            self._diagnostic(
                node,
                "Return statement is outside a function.",
                "Return statements are only valid inside a function body.",
                "Move this statement into a function or remove it.",
            )
            if expression is not None:
                self._expression_type(expression)
            return

        expected = self.current_function["return_type"]
        if expected == "void":
            if expression is not None:
                actual = self._expression_type(expression)
                self._diagnostic(
                    node,
                    "A void function cannot return a value.",
                    f"The current function has return type void, but the expression has type {actual or 'unknown'}.",
                    "Use 'return;' or change the function return type.",
                )
        elif expression is None:
            self._diagnostic(
                node,
                f"Function must return a value of type {expected}.",
                "A non-void function cannot use an empty return statement.",
                f"Return an expression compatible with {expected}.",
            )
        else:
            actual = self._expression_type(expression)
            self._check_assignment_type(expected, actual, expression, "return value")

    def _check_condition(self, expression: dict[str, Any], construct: str) -> None:
        actual = self._expression_type(expression)
        if actual is not None and actual not in _NUMERIC_TYPES:
            self._diagnostic(
                expression,
                f"The {construct} condition must have a numeric type.",
                f"The condition has type {actual}, which is not supported as a C condition in this subset.",
                "Use a numeric expression or comparison as the condition.",
            )

    def _check_assignment_type(
        self,
        expected: str,
        actual: str | None,
        node: dict[str, Any],
        context: str,
    ) -> None:
        if actual is None or expected == actual:
            return
        if expected in _NUMERIC_TYPES and actual in _NUMERIC_TYPES:
            return
        self._diagnostic(
            node,
            f"Type mismatch in {context}: expected {expected}, found {actual}.",
            "The value's type is not compatible with the destination type.",
            f"Use a value compatible with {expected} or change the destination type.",
        )

    def _expression_type(self, node: dict[str, Any]) -> str | None:
        kind = node["kind"]
        if kind == "error":
            return None
        if kind == "literal":
            return {
                "INTEGER": "int",
                "FLOAT": "double",
                "CHARACTER": "char",
                "STRING": "string",
            }[node["literal_type"]]
        if kind == "variable":
            entry = self._lookup_variable(node["name"], node)
            return entry["type"] if entry else None
        if kind == "call":
            return self._call_type(node)
        if kind == "assignment":
            return self._assignment_type(node)
        if kind == "unary":
            return self._unary_type(node)
        if kind == "binary":
            return self._binary_type(node)
        self._diagnostic(
            node,
            "Unsupported expression form.",
            "The semantic analyzer does not recognize this expression node.",
            "Rewrite the expression using the documented C subset.",
        )
        return None

    def _call_type(self, node: dict[str, Any]) -> str | None:
        callee = node["callee"]
        if callee["kind"] != "variable":
            self._diagnostic(
                callee,
                "Only a named function can be called in this C subset.",
                "The expression before '(' is not a function identifier.",
                "Call a declared function by its name.",
            )
            for argument in node["arguments"]:
                self._expression_type(argument)
            return None

        name = callee["name"]
        function = self.visible_functions.get(name)
        argument_types = [self._expression_type(argument) for argument in node["arguments"]]
        if function is None:
            self._diagnostic(
                callee,
                f"Function '{name}' is not declared.",
                "No function declaration is visible before this call.",
                f"Declare '{name}' with a prototype before calling it.",
            )
            return None

        expected_types = function["parameters"]
        if len(argument_types) != len(expected_types):
            self._diagnostic(
                node,
                f"Function '{name}' expects {len(expected_types)} argument(s), but received {len(argument_types)}.",
                "The number of supplied arguments does not match the function declaration.",
                f"Pass exactly {len(expected_types)} argument(s) to '{name}'.",
            )
        for argument, actual, expected in zip(node["arguments"], argument_types, expected_types):
            self._check_assignment_type(expected, actual, argument, f"argument to '{name}'")
        return function["return_type"]

    def _assignment_type(self, node: dict[str, Any]) -> str | None:
        target = node["target"]
        if target["kind"] != "variable":
            self._diagnostic(
                target,
                "The left side of an assignment must be a variable.",
                "This expression is not an assignable object in the supported C subset.",
                "Assign to a declared variable.",
            )
            self._expression_type(node["value"])
            return None

        operator = node["operator"]
        entry = self._lookup_variable(target["name"], target, read=operator != "=")
        value_type = self._expression_type(node["value"])
        if entry is None:
            return None
        target_type = entry["type"]
        if operator == "=":
            self._check_assignment_type(target_type, value_type, node["value"], f"assignment to '{target['name']}'")
        elif value_type is not None and (
            target_type not in _NUMERIC_TYPES or value_type not in _NUMERIC_TYPES
        ):
            self._diagnostic(
                node,
                f"Operator '{operator}' requires numeric operands.",
                f"The assignment combines {target_type} and {value_type}.",
                "Use a numeric variable and numeric expression with a compound assignment.",
            )
        return target_type

    def _unary_type(self, node: dict[str, Any]) -> str | None:
        operand = node["operand"]
        operator = node["operator"]
        if operator in {"++", "--"}:
            if operand["kind"] != "variable":
                self._diagnostic(
                    operand,
                    f"Operator '{operator}' requires a variable.",
                    "Increment and decrement modify an assignable variable.",
                    "Apply the operator directly to a declared numeric variable.",
                )
                self._expression_type(operand)
                return None
            entry = self._lookup_variable(operand["name"], operand)
            if entry and entry["type"] not in _NUMERIC_TYPES:
                self._diagnostic(
                    node,
                    f"Operator '{operator}' requires a numeric variable.",
                    f"'{operand['name']}' has type {entry['type']}.",
                    "Use increment or decrement with an int, float, double, or char variable.",
                )
                return None
            return entry["type"] if entry else None

        operand_type = self._expression_type(operand)
        if operator == "!":
            if operand_type is not None and operand_type not in _NUMERIC_TYPES:
                self._diagnostic(
                    node,
                    "Logical negation requires a numeric operand.",
                    f"The operand has type {operand_type}.",
                    "Use ! with a numeric expression or comparison.",
                )
            return "int" if operand_type is not None else None
        if operand_type is not None and operand_type not in _NUMERIC_TYPES:
            self._diagnostic(
                node,
                f"Unary operator '{operator}' requires a numeric operand.",
                f"The operand has type {operand_type}.",
                "Use a numeric expression with this unary operator.",
            )
            return None
        return operand_type

    def _binary_type(self, node: dict[str, Any]) -> str | None:
        left_type = self._expression_type(node["left"])
        right_type = self._expression_type(node["right"])
        if left_type is None or right_type is None:
            return None

        operator = node["operator"]
        if operator in {"&&", "||"}:
            if left_type not in _NUMERIC_TYPES or right_type not in _NUMERIC_TYPES:
                self._diagnostic(
                    node,
                    f"Operator '{operator}' requires numeric operands.",
                    f"The operands have types {left_type} and {right_type}.",
                    "Use numeric expressions with logical operators.",
                )
                return None
            return "int"
        if operator in {"==", "!=", "<", ">", "<=", ">="}:
            compatible = (
                left_type in _NUMERIC_TYPES and right_type in _NUMERIC_TYPES
            ) or left_type == right_type
            if not compatible:
                self._diagnostic(
                    node,
                    f"Operator '{operator}' cannot compare {left_type} and {right_type}.",
                    "The operands do not have compatible types.",
                    "Compare values with compatible types.",
                )
                return None
            return "int"
        if left_type not in _NUMERIC_TYPES or right_type not in _NUMERIC_TYPES:
            self._diagnostic(
                node,
                f"Operator '{operator}' requires numeric operands.",
                f"The operands have types {left_type} and {right_type}.",
                "Use arithmetic operators with numeric expressions.",
            )
            return None
        if operator == "%" and (left_type not in {"int", "char"} or right_type not in {"int", "char"}):
            self._diagnostic(
                node,
                "Operator '%' requires integer operands.",
                f"The operands have types {left_type} and {right_type}.",
                "Use integer operands with the remainder operator.",
            )
            return None
        if "double" in {left_type, right_type}:
            return "double"
        if "float" in {left_type, right_type}:
            return "float"
        return "int"
