import os
import re
from datetime import datetime

import requests
from requests.auth import HTTPBasicAuth
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv
from anthropic import Anthropic

# Load the ANTHROPIC_API_KEY (and Jira credentials) from your .env file
load_dotenv()

app = Flask(__name__)

# SQLite database - stored as a single file (database.db) in the project folder.
# This survives server restarts.
basedir = os.path.abspath(os.path.dirname(__file__))
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{os.path.join(basedir, 'database.db')}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

JIRA_SITE_URL = (os.environ.get("JIRA_SITE_URL") or "").rstrip("/")
JIRA_EMAIL = os.environ.get("JIRA_EMAIL")
JIRA_API_TOKEN = os.environ.get("JIRA_API_TOKEN")


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    report_type = db.Column(db.String(100), nullable=False, default="Test summary report")
    status = db.Column(db.String(20), nullable=False, default="done")  # active | review | done
    report = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "date": self.created_at.strftime("%b %-d") if self.created_at else "",
            "report": self.report,
        }


class Diagram(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    mermaid_code = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "mermaid_code": self.mermaid_code,
            "date": self.created_at.strftime("%b %-d") if self.created_at else "",
        }


# TODO: once your templates are ready, replace these dummy examples with your BA's
# real reports so the model learns their actual tone, structure, and phrasing.
FEW_SHOT_EXAMPLES = {
    "Test summary report": [
        """Test Summary Report - Sprint 14 Regression Cycle

Summary:
Regression testing for Sprint 14 is complete. 42 of 45 planned test cases executed; 3 deferred due to environment unavailability (see Blockers). Overall pass rate: 93% (39/42 executed). No critical or high-severity defects remain open. Recommend proceeding to UAT with the 3 deferred cases carried forward and completed prior to release sign-off.

Scope:
- Payment processing module (Stripe integration)
- User account settings and profile management
- Notification preferences and email triggers

Test Results:
- Payment processing: 18/18 passed. Includes card decline handling, refund workflow, and webhook retry logic.
- Account settings: 15/17 passed. 2 failures logged (see Defects).
- Notifications: 6/7 passed. 1 failure logged (see Defects). 3 cases not executed - environment blocker.

Defects Raised:
- DEF-1142 (Medium): Profile picture upload fails silently for files over 4MB, no user-facing error shown. Assigned to dev team, fix expected Sprint 15.
- DEF-1143 (Low): Email notification for password change sent twice in rapid succession under concurrent session logout. Assigned to dev team.

Issues / Blockers:
- Staging environment was unavailable for 4 hours on Wednesday due to a database migration, delaying execution of 3 notification test cases. These have been rescheduled for Monday and do not block sign-off of the cases already completed.

Risks:
- The 3 deferred test cases cover email delivery timing, which has previously been a source of intermittent defects. Recommend these are prioritised early next sprint rather than left until the end.

Next Steps:
- Complete the 3 deferred notification test cases by Monday.
- Retest DEF-1142 and DEF-1143 once fixes are deployed to staging.
- Proceed with UAT handover for payment processing and account settings, pending final sign-off on notifications.

Prepared by: [BA Name]
Date: [Date]"""
    ],
    "Status report": [
        """Status Report - Core Payments Refactor, Week 6

Summary:
Project remains on track for the planned Sprint 16 release. Backend refactor of the payment processing service is functionally complete and in internal testing. Frontend integration is in progress and tracking to schedule. One medium-priority risk identified this week around third-party gateway rate limits (see Risks).

Progress This Week:
- Completed refactor of the transaction validation service; internal code review passed.
- Began integration testing between the new payment service and the existing checkout frontend.
- Held walkthrough session with the QA team to align on regression scope ahead of Sprint 16.

Planned vs Actual:
- On track: backend refactor (planned complete by end of week 6, delivered on time).
- Slightly behind: frontend integration (planned to start week 5, started week 6 due to a dependency on the finalised API contract).

Risks:
- The payment gateway's sandbox environment has a lower rate limit than production, which may slow integration testing if not addressed. Raised with the infrastructure team; awaiting a response on a temporary limit increase.

Issues / Blockers:
- None blocking at present. The rate limit risk above is being monitored but has not yet caused a delay.

Next Steps:
- Continue frontend integration testing through week 7.
- Confirm sandbox rate limit increase with infrastructure team by Wednesday.
- Begin drafting the regression test plan with QA ahead of Sprint 16 code freeze.

Prepared by: [BA Name]
Date: [Date]"""
    ],
}


def get_recent_reports_context(report_type: str, limit: int = 3) -> tuple[str, int]:
    """Pulls the most recent past reports of this type so Claude can spot real trends
    (recurring defects, a pass rate moving over time, a blocker that keeps coming back).
    Returns (formatted_text, count) - count is used so the UI can show the person
    exactly how many past reports were actually used for comparison."""
    recent = (
        Task.query.filter_by(report_type=report_type, status="done")
        .filter(Task.report.isnot(None))
        .order_by(Task.created_at.desc())
        .limit(limit)
        .all()
    )
    if not recent:
        return "", 0

    blocks = []
    for t in recent:
        date_str = t.created_at.strftime("%d %b %Y") if t.created_at else ""
        blocks.append(f"--- {t.name} ({date_str}) ---\n{t.report}\n")
    return "\n".join(blocks), len(recent)


def build_prompt(report_type: str, notes: str, history_context: str = "") -> str:
    """Builds the prompt sent to Claude, including few-shot examples and, if available,
    recent report history so genuine trends can be surfaced rather than invented."""
    instructions = (
        f"You are drafting a first-draft {report_type} for a Business Test Analyst. "
        "Write it in a clear, professional, concise style typical of UK software testing "
        "status reports: short headed sections, bullet points for test results/issues, "
        "plain factual tone, no fluff."
    )

    examples = FEW_SHOT_EXAMPLES.get(report_type, [])
    examples_block = ""
    if examples:
        examples_block = f"\n\nHere are examples of this BA's real past {report_type.lower()}s. Match their tone, structure, and phrasing closely:\n"
        for i, example in enumerate(examples, start=1):
            examples_block += f"\n--- Example {i} ---\n{example}\n"

    history_block = ""
    if history_context:
        history_block = (
            "\n\nHere are this project's most recent past reports of this type, for context "
            "on trends over time. If you notice a genuine pattern - e.g. the same defect type "
            "recurring across reports, a pass rate rising or falling, a blocker that keeps coming "
            "back - call it out explicitly in a short 'Trends' note near the end of the report. "
            "Only mention a trend if it is clearly supported by this history; do not invent one "
            "if the past reports do not actually show a real pattern.\n\n"
            f"{history_context}"
        )

    return (
        f"{instructions}{examples_block}{history_block}\n\n"
        f"Now use these raw notes as the source material for the new report:\n\n{notes}\n\n"
        "Produce only the report text, formatted with clear section headings "
        "(e.g. Summary, Test Results, Issues/Blockers, Trends (only if genuinely supported by "
        "the history provided), Next Steps) as appropriate."
    )


def build_diagram_prompt(description: str) -> str:
    """Builds the prompt sent to Claude asking for a Mermaid sequence diagram."""
    return (
        "Convert the following description of a process, system interaction, or user "
        "flow into a Mermaid sequence diagram.\n\n"
        "Rules:\n"
        "- Respond with ONLY valid Mermaid sequence diagram syntax, nothing else.\n"
        "- Start the response with 'sequenceDiagram' on the first line.\n"
        "- Do not include markdown code fences (no ```), explanations, or any text "
        "before or after the diagram code.\n"
        "- Use 'participant' for system/object boxes and 'actor' for human roles "
        "(e.g. actor Customer, participant PaymentAPI).\n"
        "- Do NOT use activation bars at all: no '+'/'-' shorthand on arrows, and no "
        "standalone 'activate'/'deactivate' lines. These frequently become unbalanced "
        "and break rendering whenever alt/opt/else branches are involved, since Mermaid "
        "reads every branch in one continuous sequence rather than picking just one "
        "path. Use plain arrows for every message instead (e.g. 'A->>B: doSomething()').\n"
        "- Use opt/alt blocks for any conditional branches or error paths mentioned.\n"
        "- Add 'autonumber' as the second line so messages are numbered in order.\n\n"
        f"Description:\n{description}"
    )


def clean_mermaid_code(text: str) -> str:
    """Strips markdown code fences if Claude wraps the response in ```mermaid ... ```."""
    text = text.strip()
    if text.startswith("```"):
        lines = [line for line in text.split("\n") if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    return text


with app.app_context():
    db.create_all()


# Maps the URL slug used in /reports/<slug> to the exact report_type label
# stored on each Task row. Keep these in sync with the <option> values used
# in the "+ New Task" forms.
REPORT_TYPE_LABELS = {
    "test-summary": "Test summary report",
    "status": "Status report",
}


# ---------------------------------------------------------------------------
# Jira integration helpers
# ---------------------------------------------------------------------------

def jira_configured() -> bool:
    return bool(JIRA_SITE_URL and JIRA_EMAIL and JIRA_API_TOKEN)


def jira_get(path: str, params: dict | None = None):
    """Makes an authenticated GET request to the Jira REST API. Raises for HTTP errors."""
    url = f"{JIRA_SITE_URL}{path}"
    response = requests.get(
        url,
        params=params,
        auth=HTTPBasicAuth(JIRA_EMAIL, JIRA_API_TOKEN),
        headers={"Accept": "application/json"},
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def jira_post(path: str, json_body: dict):
    url = f"{JIRA_SITE_URL}{path}"
    response = requests.post(
        url,
        json=json_body,
        auth=HTTPBasicAuth(JIRA_EMAIL, JIRA_API_TOKEN),
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        timeout=15,
    )
    response.raise_for_status()
    return response


def adf_to_text(node) -> str:
    """Jira Cloud returns rich text fields (like description) in Atlassian Document
    Format - a nested JSON structure, not plain text. This walks that structure and
    extracts readable plain text. Only handles the common node types; unusual
    formatting may be simplified or dropped, which is fine for feeding into a prompt."""
    if not node:
        return ""
    if isinstance(node, str):
        return node

    node_type = node.get("type")
    parts = []

    if node_type == "text":
        return node.get("text", "")

    for child in node.get("content", []) or []:
        parts.append(adf_to_text(child))

    text = "".join(parts) if node_type in ("text",) else " ".join(p for p in parts if p)

    if node_type in ("paragraph", "heading", "listItem"):
        text += "\n"

    return text


def extract_description_text(fields: dict) -> str:
    description = fields.get("description")
    if not description:
        return ""
    if isinstance(description, str):
        return description
    return adf_to_text(description).strip()


CLOSE_LIKE_TRANSITION_NAMES = {"done", "closed", "close", "resolve", "resolved"}


@app.route("/")
def index():
    tasks = Task.query.order_by(Task.created_at.desc()).all()
    return render_template(
        "index.html",
        tasks=[t.to_dict() for t in tasks],
        test_summary_count=Task.query.filter_by(report_type="Test summary report").count(),
        status_report_count=Task.query.filter_by(report_type="Status report").count(),
        diagram_count=Diagram.query.count(),
        few_shot_count=sum(len(examples) for examples in FEW_SHOT_EXAMPLES.values()),
    )


@app.route("/api/generate-report", methods=["POST"])
def generate_report():
    data = request.get_json(force=True)
    report_type = data.get("report_type", "Test summary report")
    notes = (data.get("notes") or "").strip()

    if not notes:
        return jsonify({"error": "Please provide some raw notes or test data."}), 400

    prompt_history, history_count = get_recent_reports_context(report_type)
    prompt = build_prompt(report_type, notes, history_context=prompt_history)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1200,
            messages=[{"role": "user", "content": prompt}],
        )
        report_text = "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": f"Generation failed: {exc}"}), 500

    return jsonify({"report": report_text, "history_count": history_count})


@app.route("/api/tasks", methods=["POST"])
def save_task():
    data = request.get_json(force=True)
    name = (data.get("name") or "Untitled task").strip()
    report_type = data.get("report_type", "Test summary report")
    report = (data.get("report") or "").strip()

    if not report:
        return jsonify({"error": "Nothing to save - the report is empty."}), 400

    task = Task(name=name, report_type=report_type, status="done", report=report)
    db.session.add(task)
    db.session.commit()

    return jsonify(task.to_dict())


@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    task = Task.query.get(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404

    db.session.delete(task)
    db.session.commit()
    return jsonify({"deleted": True, "id": task_id})


@app.route("/reports/<report_type_slug>")
def report_type_page(report_type_slug):
    label = REPORT_TYPE_LABELS.get(report_type_slug)
    if label is None:
        return "Unknown report type.", 404

    tasks = (
        Task.query.filter_by(report_type=label)
        .order_by(Task.created_at.desc())
        .all()
    )
    return render_template(
        "report_type.html",
        tasks=[t.to_dict() for t in tasks],
        report_type_slug=report_type_slug,
        report_type_label=label,
        jira_configured=jira_configured(),
    )


@app.route("/diagrams")
def diagrams_page():
    diagrams = Diagram.query.order_by(Diagram.created_at.desc()).all()
    return render_template("diagrams.html", diagrams=[d.to_dict() for d in diagrams])


@app.route("/api/generate-diagram", methods=["POST"])
def generate_diagram():
    data = request.get_json(force=True)
    name = (data.get("name") or "Untitled diagram").strip()
    description = (data.get("description") or "").strip()

    if not description:
        return jsonify({"error": "Please describe the flow you want diagrammed."}), 400

    prompt = build_diagram_prompt(description)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        raw_text = "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
        mermaid_code = clean_mermaid_code(raw_text)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": f"Generation failed: {exc}"}), 500

    diagram = Diagram(name=name, description=description, mermaid_code=mermaid_code)
    db.session.add(diagram)
    db.session.commit()

    return jsonify(diagram.to_dict())


@app.route("/api/diagrams/<int:diagram_id>", methods=["DELETE"])
def delete_diagram(diagram_id):
    diagram = Diagram.query.get(diagram_id)
    if diagram is None:
        return jsonify({"error": "Diagram not found."}), 404

    db.session.delete(diagram)
    db.session.commit()
    return jsonify({"deleted": True, "id": diagram_id})


# ---------------------------------------------------------------------------
# Jira integration routes
# ---------------------------------------------------------------------------

@app.route("/api/jira/projects")
def jira_projects():
    if not jira_configured():
        return jsonify({"error": "Jira is not configured. Add JIRA_SITE_URL, JIRA_EMAIL and JIRA_API_TOKEN to your .env file."}), 400
    try:
        data = jira_get("/rest/api/3/project/search")
    except requests.HTTPError as exc:
        return jsonify({"error": f"Could not reach Jira: {exc}"}), 502
    except requests.RequestException as exc:
        return jsonify({"error": f"Could not reach Jira: {exc}"}), 502

    projects = [{"key": p["key"], "name": p["name"]} for p in data.get("values", [])]
    return jsonify({"projects": projects})


@app.route("/api/jira/boards")
def jira_boards():
    project_key = request.args.get("project_key")
    if not project_key:
        return jsonify({"error": "project_key is required."}), 400
    try:
        data = jira_get("/rest/agile/1.0/board", params={"projectKeyOrId": project_key})
    except requests.RequestException as exc:
        return jsonify({"error": f"Could not reach Jira: {exc}"}), 502

    boards = [{"id": b["id"], "name": b["name"]} for b in data.get("values", [])]
    return jsonify({"boards": boards})


@app.route("/api/jira/sprints")
def jira_sprints():
    board_id = request.args.get("board_id")
    if not board_id:
        return jsonify({"error": "board_id is required."}), 400
    try:
        data = jira_get(f"/rest/agile/1.0/board/{board_id}/sprint", params={"state": "active,future,closed"})
    except requests.RequestException as exc:
        return jsonify({"error": f"Could not reach Jira: {exc}"}), 502

    sprints = [{"id": s["id"], "name": s["name"], "state": s.get("state")} for s in data.get("values", [])]
    return jsonify({"sprints": sprints})


@app.route("/api/jira/sprint-issues")
def jira_sprint_issues():
    sprint_id = request.args.get("sprint_id")
    if not sprint_id:
        return jsonify({"error": "sprint_id is required."}), 400
    try:
        data = jira_get(
            f"/rest/agile/1.0/sprint/{sprint_id}/issue",
            params={"fields": "summary,status,issuetype,description"},
        )
    except requests.RequestException as exc:
        return jsonify({"error": f"Could not reach Jira: {exc}"}), 502

    issues = []
    for issue in data.get("issues", []):
        fields = issue.get("fields", {})
        issues.append({
            "key": issue.get("key"),
            "summary": fields.get("summary", ""),
            "status": (fields.get("status") or {}).get("name", "Unknown"),
            "issue_type": (fields.get("issuetype") or {}).get("name", "Task"),
            "description": extract_description_text(fields),
        })

    return jsonify({"issues": issues})


@app.route("/api/generate-report-from-jira", methods=["POST"])
def generate_report_from_jira():
    data = request.get_json(force=True)
    report_type = data.get("report_type", "Test summary report")
    sprint_name = data.get("sprint_name", "Sprint")
    issues = data.get("issues", [])

    if not issues:
        return jsonify({"error": "Select at least one Jira issue first."}), 400

    notes_lines = [f"Data pulled from Jira sprint: {sprint_name}", ""]
    for issue in issues:
        line = f"- [{issue.get('key')}] ({issue.get('issue_type', 'Task')}, status: {issue.get('status', 'Unknown')}) {issue.get('summary', '')}"
        notes_lines.append(line)
        if issue.get("description"):
            notes_lines.append(f"  Description: {issue['description'][:400]}")
    notes = "\n".join(notes_lines)

    prompt_history, history_count = get_recent_reports_context(report_type)
    prompt = build_prompt(report_type, notes, history_context=prompt_history)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1200,
            messages=[{"role": "user", "content": prompt}],
        )
        report_text = "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": f"Generation failed: {exc}"}), 500

    # Second, separate call: ask Claude which tickets look done and should be
    # suggested for closure. Kept as structured JSON, separate from the report
    # text itself, so a parsing hiccup here can't corrupt the report.
    suggestion_prompt = (
        "You are reviewing Jira tickets alongside testing/status notes. Based on the "
        "information below, decide which ticket keys appear to be genuinely complete "
        "and ready to close (e.g. tests passed, work confirmed done). Do NOT suggest "
        "closing a ticket if the notes mention it failed, is blocked, or is incomplete.\n\n"
        f"{notes}\n\n"
        "Respond with ONLY a JSON array, no other text, no markdown fences. Each item: "
        '{"key": "PROJ-123", "reason": "short reason why this looks done"}. '
        "If none look ready to close, respond with an empty array []."
    )

    suggested_closures = []
    try:
        suggestion_response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            messages=[{"role": "user", "content": suggestion_prompt}],
        )
        suggestion_text = "".join(
            block.text for block in suggestion_response.content if block.type == "text"
        ).strip()
        suggestion_text = clean_mermaid_code(suggestion_text)  # reuses the ```-stripping helper
        import json
        suggested_closures = json.loads(suggestion_text)
    except Exception:  # noqa: BLE001 - closure suggestions are a bonus, never block the report
        suggested_closures = []

    return jsonify({"report": report_text, "suggested_closures": suggested_closures, "history_count": history_count})


@app.route("/api/jira/close-issue", methods=["POST"])
def jira_close_issue():
    data = request.get_json(force=True)
    issue_key = data.get("issue_key")
    if not issue_key:
        return jsonify({"error": "issue_key is required."}), 400

    try:
        transitions_data = jira_get(f"/rest/api/3/issue/{issue_key}/transitions")
    except requests.RequestException as exc:
        return jsonify({"error": f"Could not fetch transitions for {issue_key}: {exc}"}), 502

    available = transitions_data.get("transitions", [])
    match = None
    for t in available:
        if t.get("name", "").strip().lower() in CLOSE_LIKE_TRANSITION_NAMES:
            match = t
            break

    if match is None:
        names = ", ".join(t.get("name", "?") for t in available)
        return jsonify({
            "error": f"Could not find a 'Done/Closed' style transition for {issue_key}. "
                     f"Available transitions on this ticket: {names or 'none'}."
        }), 422

    try:
        jira_post(f"/rest/api/3/issue/{issue_key}/transitions", {"transition": {"id": match["id"]}})
    except requests.RequestException as exc:
        return jsonify({"error": f"Could not close {issue_key}: {exc}"}), 502

    return jsonify({"closed": True, "issue_key": issue_key, "transition_used": match.get("name")})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
