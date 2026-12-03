# BA Report Generator



An AI-powered assistant that automates a business analyst's reporting work. It drafts test summary and status reports in a specific BA's writing style, turns plain-English descriptions into sequence diagrams, and pulls real ticket data from Jira.

**Built with:** Python, Flask, SQLite, the Claude API, Jira REST API, Mermaid.js

## Screenshots
<img width="1267" height="713" alt="dashboard look" src="https://github.com/user-attachments/assets/b174150f-2ee8-49ec-98ca-f132dcd56779" />

<img width="544" height="441" alt="input results " src="https://github.com/user-attachments/assets/135fa966-fa92-40bc-b24f-11eeacdca6af" />

<img width="1269" height="711" alt="new task selection" src="https://github.com/user-attachments/assets/0cf66b29-23a4-4222-a384-dae26e9d6966" />

<img width="524" height="452" alt="results from input" src="https://github.com/user-attachments/assets/c927a434-1a23-4225-97d0-077031dbc413" />

<img width="641" height="508" alt="sequence diagram" src="https://github.com/user-attachments/assets/7dfe057a-3c28-4292-b867-287cbe285707" />



## Features

- **Style-matched reports:** drafts reports in a BA's own writing style using few-shot examples
- **Diagram generation:** turns plain-English descriptions into sequence diagrams, rendered live
- **Jira integration:** imports sprint tickets and generates reports from real data
- **Human in the loop:** suggests tickets to close, but nothing changes in Jira until you confirm
- **Trend detection:** uses your last three saved reports to spot patterns in new ones

## Project structure

```
ba_report_generator/
├── app.py
├── requirements.txt
├── .env.example
├── templates/
│   ├── index.html          # Overview / dashboard
│   ├── report_type.html    # Test Summary Reports / Status Reports pages
│   └── diagrams.html
├── static/
│   ├── css/style.css
│   └── js/
│       ├── main.js
│       ├── report_type.js
│       ├── diagrams.js
│       └── jira_import.js
└── README.md
```

## Setup (macOS, step by step)

1. git clone https://github.com/Mustafa7811/Business-Analyst-Assistant-.git
cd Business-Analyst-Assistant-
2. Open a terminal in VS Code (`` Ctrl+` ``).
3. Create and activate a virtual environment:
   ```
   python3 -m venv venv
   source venv/bin/activate
   ```
4. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
5. Copy the env file and fill in your real values:
   ```
   cp .env.example .env
   ```
   Open `.env` and set `ANTHROPIC_API_KEY`. The Jira variables are optional -
   only needed if you want the "Import from Jira" feature (see below).
6. Run it:
   ```
   python app.py
   ```
7. Open **http://127.0.0.1:5000** in your browser.

## Setting up Jira (optional feature)

1. Sign up for a free Jira trial at atlassian.com if you don't have one.
2. Create a project using the "Scrum" template so you get sprints.
3. Generate an API token at:
   https://id.atlassian.com/manage-profile/security/api-tokens
4. In your `.env` file, set:
   - `JIRA_SITE_URL` - e.g. `https://yourname.atlassian.net`
   - `JIRA_EMAIL` - the email you signed up to Jira with
   - `JIRA_API_TOKEN` - the token from step 3
5. Restart the app. The "Import from Jira" button on the Test Summary Reports
   and Status Reports pages will now be enabled.

### How the Jira import works

1. Click **Import from Jira**, pick a project, board, and sprint.
2. Review the list of tickets in that sprint and tick which ones to include.
3. Click **Generate draft** - the app builds a summary of those tickets and
   sends it to Claude the same way manually-typed notes would be used.
4. Alongside the report, Claude also suggests which tickets look complete and
   ready to close, with a short reason for each.
5. **Nothing is closed automatically.** You review the suggested list, untick
   anything you disagree with, and click **Close selected tickets** to
   actually transition those tickets to Done/Closed in Jira. This is a
   deliberate safety choice - an AI reading messy notes should never
   silently change real tickets without a human confirming first.

## Style examples (few-shot)

`FEW_SHOT_EXAMPLES` in `app.py` is a dictionary keyed by report type, each
holding one or more example reports Claude uses to match tone and structure.
Currently these are realistic dummy examples. Replace them with your BA's
real past reports once available - no other code changes are needed.

## Troubleshooting

- **"ModuleNotFoundError"** - make sure `(venv)` is active before running pip/python.
- **"Generation failed"** - check your Anthropic API key in `.env`.
- **Jira errors ("Could not reach Jira")** - double check `JIRA_SITE_URL` has
  no trailing slash issues, and that the email/token pair is correct. Jira
  API errors usually include a specific reason in the message shown.
- **"Could not find a Done/Closed style transition"** - your Jira project's
  workflow might use a different status name than expected. The error message
  lists the actual transitions available on that ticket so you can see what
  it's called in your workflow.
