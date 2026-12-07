from flask import Flask, jsonify, render_template, request

from analyzer.lexer import tokenize
from analyzer.parser import Parser
from analyzer.semantic import SemanticAnalyzer


app = Flask(__name__)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("code"), str):
        return jsonify({"error": "Request body must be JSON with a string 'code' field."}), 400

    code = payload["code"]
    if not code.strip():
        return jsonify({"error": "Please enter C code."}), 400

    try:
        tokens, lexical_errors = tokenize(code)
        parser = Parser(tokens)
        program = parser.parse()
        semantic_errors, warnings, symbols = SemanticAnalyzer().analyze(program)
    except Exception:
        app.logger.exception("Unexpected failure while analyzing submitted C source.")
        return jsonify({"error": "Analysis failed unexpectedly. Check the server log for details."}), 500

    errors = lexical_errors + parser.errors + semantic_errors
    return jsonify(
        {
            "tokens": [
                {
                    "type": token.type,
                    "value": token.value,
                    "line": token.line,
                    "column": token.column,
                }
                for token in tokens
                if token.type not in {"EOF", "ERROR"}
            ],
            "errors": errors,
            "warnings": warnings,
            "symbols": symbols,
            "summary": {
                "lexical": len(lexical_errors),
                "syntax": len(parser.errors),
                "semantic": len(semantic_errors),
                "total": len(errors),
                "warnings": len(warnings),
            },
        }
    )


if __name__ == "__main__":
    app.run(debug=False)
