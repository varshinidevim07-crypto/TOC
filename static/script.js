const code = document.getElementById("code");
const lineNumbers = document.getElementById("lines");
const runButton = document.getElementById("run");
const requestError = document.getElementById("requestError");

const sampleCode = `int sum(int left, int right) {
    return left + right;
}

int main(void) {
    int total = sum(10, 20);
    if (total > 0) {
        total = total + 1;
    }
    return 0;
}`;

const emptyViews = {
    diagnostics: '<div class="empty-state"><span class="empty-icon">⌁</span><p>Run analysis to see categorized diagnostics and corrections.</p></div>',
    symbols: '<div class="empty-state"><span class="empty-icon">◇</span><p>The symbol table will appear here after analysis.</p></div>',
    tokens: '<div class="empty-state"><span class="empty-icon">#</span><p>The token list will appear here after analysis.</p></div>',
    report: '<div class="empty-state"><span class="empty-icon">▤</span><p>Your analysis report will appear here after analysis.</p></div>',
};

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
    })[character]);
}

function updateLineNumbers(errors = [], warnings = []) {
    const lineCount = code.value.split("\n").length;
    const errorLines = new Set(errors.map(item => Number(item.line)));
    const warningLines = new Set(warnings.map(item => Number(item.line)));
    lineNumbers.innerHTML = Array.from({ length: lineCount }, (_, index) => {
        const number = index + 1;
        const className = errorLines.has(number) ? "line-error" : warningLines.has(number) ? "line-warning" : "";
        return `<span class="${className}">${number}</span>`;
    }).join("\n");
    lineNumbers.scrollTop = code.scrollTop;
}

function showTab(tabId) {
    document.querySelectorAll(".tab").forEach(button => {
        const active = button.dataset.tab === tabId;
        button.classList.toggle("active", active);
        button.setAttribute("aria-selected", String(active));
    });
    document.querySelectorAll(".tab-content").forEach(panel => {
        panel.classList.toggle("is-hidden", panel.id !== tabId);
    });
}

function renderTable(id, rows, columns) {
    const container = document.getElementById(id);
    if (!rows.length) {
        container.innerHTML = '<div class="empty-state"><p>No data to display.</p></div>';
        return;
    }
    container.innerHTML = `<div class="table-wrap"><table class="data-table">
        <thead><tr>${columns.map(column => `<th>${escapeHtml(column[1])}</th>`).join("")}</tr></thead>
        <tbody>${rows.map(row => `<tr>${columns.map(column => `<td>${escapeHtml(row[column[0]])}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>`;
}

function renderDiagnostics(errors, warnings) {
    const container = document.getElementById("diagnostics");
    if (!errors.length && !warnings.length) {
        container.innerHTML = '<div class="success-state"><span>✓</span><div><strong>No errors detected</strong><p>The submitted source passed all supported analysis checks.</p></div></div>';
        return;
    }

    const groups = [
        ["Lexical", "Lexical analysis"],
        ["Syntax", "Syntax analysis"],
        ["Semantic", "Semantic analysis"],
    ];
    let markup = "";
    groups.forEach(([phase, title]) => {
        const items = errors.filter(error => error.phase === phase);
        if (!items.length) return;
        markup += `<section class="diagnostic-group"><h3>${title}<span>${items.length}</span></h3>`;
        markup += items.map(error => `<article class="issue-card">
            <div class="issue-title"><span class="severity error-severity">ERROR</span><button class="location-link" type="button" data-line="${Number(error.line)}" data-column="${Number(error.column)}">Line ${Number(error.line)} : ${Number(error.column)}</button></div>
            <p class="issue-message">${escapeHtml(error.message)}</p>
            <p class="issue-explanation">${escapeHtml(error.explanation)}</p>
            <div class="suggestion"><strong>Suggested correction</strong><span>${escapeHtml(error.suggestion)}</span></div>
        </article>`).join("");
        markup += "</section>";
    });

    if (warnings.length) {
        markup += `<section class="diagnostic-group"><h3>Warnings<span>${warnings.length}</span></h3>`;
        markup += warnings.map(warning => `<article class="issue-card warning-card">
            <div class="issue-title"><span class="severity warning-severity">WARNING</span><button class="location-link" type="button" data-line="${Number(warning.line)}" data-column="${Number(warning.column)}">Line ${Number(warning.line)} : ${Number(warning.column)}</button></div>
            <p class="issue-message">${escapeHtml(warning.message)}</p>
            <p class="issue-explanation">${escapeHtml(warning.explanation)}</p>
            <div class="suggestion"><strong>Suggested correction</strong><span>${escapeHtml(warning.suggestion)}</span></div>
        </article>`).join("");
        markup += "</section>";
    }

    container.innerHTML = markup;
    container.querySelectorAll(".location-link").forEach(button => {
        button.addEventListener("click", () => {
            const targetLine = Number(button.dataset.line);
            const lines = code.value.split("\n");
            const start = lines.slice(0, targetLine - 1).reduce((total, line) => total + line.length + 1, 0);
            const column = Math.max(0, Number(button.dataset.column) - 1);
            code.focus();
            code.setSelectionRange(start + column, start + column);
        });
    });
}

function renderReport(data) {
    const { lexical, syntax, semantic, total, warnings } = data.summary;
    const resultText = total === 0
        ? "No lexical, syntax or semantic errors were found."
        : `${total} error${total === 1 ? "" : "s"} found across the analysis phases.`;
    document.getElementById("report").innerHTML = `<div class="report">
        <div class="report-result ${total === 0 ? "report-clean" : "report-issues"}">${escapeHtml(resultText)}</div>
        <h3>Phase results</h3>
        <ul>
            <li><span>Lexical errors</span><strong>${lexical}</strong></li>
            <li><span>Syntax errors</span><strong>${syntax}</strong></li>
            <li><span>Semantic errors</span><strong>${semantic}</strong></li>
            <li><span>Warnings</span><strong>${warnings}</strong></li>
        </ul>
        <h3>Analysis scope</h3>
        <p>Checks tokens, supported statement and expression grammar, identifier scope, types, function declarations and calls, and return values. This educational analyzer does not execute or compile the submitted code.</p>
    </div>`;
}

function resetResults(statusText = "Ready to analyze") {
    ["lex", "syn", "sem", "warningCount", "total"].forEach(id => {
        document.getElementById(id).textContent = "—";
    });
    Object.entries(emptyViews).forEach(([id, markup]) => {
        document.getElementById(id).innerHTML = markup;
    });
    document.getElementById("status").textContent = statusText;
    updateLineNumbers();
}

code.addEventListener("input", () => {
    requestError.hidden = true;
    resetResults("Source changed · analyze to refresh");
});
code.addEventListener("scroll", () => {
    lineNumbers.scrollTop = code.scrollTop;
});

document.getElementById("sampleBtn").addEventListener("click", () => {
    code.value = sampleCode;
    resetResults("Sample loaded · ready to analyze");
    code.focus();
});

document.getElementById("clearBtn").addEventListener("click", () => {
    code.value = "";
    requestError.hidden = true;
    resetResults("Editor cleared");
    code.focus();
});

document.querySelectorAll(".tab").forEach(button => {
    button.addEventListener("click", () => showTab(button.dataset.tab));
});

runButton.addEventListener("click", async () => {
    requestError.hidden = true;
    runButton.disabled = true;
    runButton.innerHTML = '<span class="spinner" aria-hidden="true"></span> Analyzing';
    document.getElementById("status").textContent = "Analysis in progress";
    try {
        const response = await fetch("/analyze", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ code: code.value }),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "The analysis request failed.");

        const { lexical, syntax, semantic, total, warnings } = data.summary;
        document.getElementById("lex").textContent = lexical;
        document.getElementById("syn").textContent = syntax;
        document.getElementById("sem").textContent = semantic;
        document.getElementById("warningCount").textContent = warnings;
        document.getElementById("total").textContent = total;
        document.getElementById("status").textContent = total
            ? `${total} error${total === 1 ? "" : "s"}${warnings ? ` · ${warnings} warning${warnings === 1 ? "" : "s"}` : ""}`
            : warnings ? `No errors · ${warnings} warning${warnings === 1 ? "" : "s"}` : "Analysis complete · no errors";

        renderDiagnostics(data.errors, data.warnings);
        renderTable("symbols", data.symbols, [
            ["name", "Name"], ["type", "Type"], ["kind", "Kind"],
            ["scope", "Scope"], ["line", "Line"], ["parameters", "Parameters"],
        ]);
        renderTable("tokens", data.tokens, [
            ["value", "Lexeme"], ["type", "Token"], ["line", "Line"], ["column", "Column"],
        ]);
        renderReport(data);
        updateLineNumbers(data.errors, data.warnings);
    } catch (error) {
        requestError.textContent = error.message || "Unable to contact the analyzer.";
        requestError.hidden = false;
        document.getElementById("status").textContent = "Analysis failed";
    } finally {
        runButton.disabled = false;
        runButton.innerHTML = '<span aria-hidden="true">▶</span> Analyze code';
    }
});

updateLineNumbers();
