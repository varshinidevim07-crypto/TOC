import unittest

from app import app
from analyzer.lexer import tokenize
from analyzer.parser import Parser
from analyzer.semantic import SemanticAnalyzer


CASES = {
    "valid": (
        """int main() {
    int a = 10;
    int b = 20;
    int sum = a + b;
    return 0;
}""",
        (0, 0, 0),
    ),
    "missing_semicolon": (
        """int main() {
    int a = 10
    return 0;
}""",
        (0, 1, 0),
    ),
    "undeclared_variable": (
        """int main() {
    int a = 10;
    b = a + 5;
    return 0;
}""",
        (0, 0, 1),
    ),
    "duplicate_declaration": (
        """int main() {
    int a = 10;
    int a = 20;
    return 0;
}""",
        (0, 0, 1),
    ),
    "invalid_character": (
        """int main() {
    int a = 10;
    a = a @ 5;
    return 0;
}""",
        (1, 0, 0),
    ),
    "nested_scope": (
        """int main() {
    int a = 10;
    {
        int b = 20;
    }
    return 0;
}""",
        (0, 0, 0),
    ),
}


def analyze(source):
    tokens, lexical_errors = tokenize(source)
    parser = Parser(tokens)
    program = parser.parse()
    semantic_errors, warnings, symbols = SemanticAnalyzer().analyze(program)
    return {
        "lexical": lexical_errors,
        "syntax": parser.errors,
        "semantic": semantic_errors,
        "warnings": warnings,
        "symbols": symbols,
    }


class AnalyzerTests(unittest.TestCase):
    def test_requested_programs(self):
        client = app.test_client()
        for name, (source, expected_counts) in CASES.items():
            with self.subTest(program=name):
                response = client.post("/analyze", json={"code": source})
                self.assertEqual(response.status_code, 200)
                counts = tuple(
                    response.get_json()["summary"][phase]
                    for phase in ("lexical", "syntax", "semantic")
                )
                self.assertEqual(counts, expected_counts)

    def test_invalid_character_reports_its_exact_location_without_cascades(self):
        result = analyze(CASES["invalid_character"][0])
        diagnostic = result["lexical"][0]
        self.assertEqual((diagnostic["line"], diagnostic["column"]), (3, 11))
        self.assertIn("@", diagnostic["message"])
        self.assertEqual(result["syntax"], [])

    def test_missing_semicolon_has_correction_details(self):
        result = analyze(CASES["missing_semicolon"][0])
        diagnostic = result["syntax"][0]
        self.assertIn("semicolon", diagnostic["message"])
        self.assertTrue(diagnostic["explanation"])
        self.assertTrue(diagnostic["suggestion"])

    def test_functions_calls_and_control_flow(self):
        result = analyze(
            """int add(int left, int right) {
    return left + right;
}
int main(void) {
    int total = 0;
    for (int i = 0; i < 4; i++) {
        total += add(i, 1);
    }
    while (total < 10) {
        total = total + 1;
    }
    if (total == 10) {
        return 0;
    } else {
        return 1;
    }
}"""
        )
        self.assertEqual(
            (len(result["lexical"]), len(result["syntax"]), len(result["semantic"])),
            (0, 0, 0),
        )

    def test_semantic_type_scope_and_function_diagnostics(self):
        result = analyze(
            """int main() {
    int number = "text";
    {
        int hidden = 1;
    }
    hidden = 2;
    missing();
    return;
}"""
        )
        messages = [item["message"] for item in result["semantic"]]
        self.assertTrue(any("Type mismatch" in message for message in messages))
        self.assertTrue(any("Variable 'hidden' is not declared" in message for message in messages))
        self.assertTrue(any("Function 'missing' is not declared" in message for message in messages))
        self.assertTrue(any("must return a value" in message for message in messages))

    def test_function_prototypes_and_declaration_order(self):
        declared_first = analyze(
            """int later(int value);
int main() { return later(2); }
int later(int input) { return input; }"""
        )
        self.assertEqual(declared_first["syntax"], [])
        self.assertEqual(declared_first["semantic"], [])

        declared_after = analyze(
            """int main() { return later(); }
int later() { return 0; }"""
        )
        self.assertTrue(
            any("Function 'later' is not declared" in item["message"] for item in declared_after["semantic"])
        )

    def test_unused_local_is_reported_as_a_warning_not_an_error(self):
        result = analyze("int main() { int unused = 1; return 0; }")
        self.assertEqual(result["lexical"] + result["syntax"] + result["semantic"], [])
        self.assertEqual(len(result["warnings"]), 1)
        self.assertIn("never read", result["warnings"][0]["message"])

    def test_function_argument_count_and_type_are_checked(self):
        result = analyze(
            """int value(int input) { return input; }
int main() { return value("wrong", 1); }"""
        )
        messages = [item["message"] for item in result["semantic"]]
        self.assertTrue(any("expects 1 argument" in message for message in messages))
        self.assertTrue(any("Type mismatch" in message for message in messages))

    def test_unmatched_brace_and_unsupported_array_are_reported(self):
        missing_brace = analyze("int main() { return 0;")
        self.assertTrue(any("closing brace" in item["message"] for item in missing_brace["syntax"]))

        unsupported_array = analyze("int main() { int values[3]; return 0; }")
        self.assertTrue(any("Array declarators are not supported" in item["message"] for item in unsupported_array["syntax"]))

        unsupported_statement = analyze("int main() { break; return 0; }")
        self.assertTrue(any("keyword 'break' is not supported" in item["message"] for item in unsupported_statement["syntax"]))

    def test_flask_endpoint_uses_submitted_source_and_handles_empty_input(self):
        client = app.test_client()
        response = client.post(
            "/analyze",
            json={"code": "int main() { int value = 2; return value; }"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["summary"]["total"], 0)
        self.assertTrue(any(token["value"] == "value" for token in response.get_json()["tokens"]))

        empty_response = client.post("/analyze", json={"code": "  "})
        self.assertEqual(empty_response.status_code, 400)
        self.assertIn("error", empty_response.get_json())


if __name__ == "__main__":
    unittest.main()
