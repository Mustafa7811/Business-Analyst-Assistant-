let currentSprintIssues = {}; // keyed by issue key, holds full issue data fetched from Jira
let currentSprintName = '';

function openJiraModal() {
  document.getElementById('jira-modal-overlay').classList.add('open');
  document.getElementById('jira-step-select').style.display = 'block';
  document.getElementById('jira-step-issues').style.display = 'none';
  document.getElementById('jira-loading').style.display = 'none';
  document.getElementById('jira-result').style.display = 'none';
  document.getElementById('jira-select-error').textContent = '';
  document.getElementById('jira-modal-title').textContent = 'Import from Jira';
  document.getElementById('jira-history-note').style.display = 'none';
  loadJiraProjects();
}

function closeJiraModal() {
  document.getElementById('jira-modal-overlay').classList.remove('open');
}

async function loadJiraProjects() {
  const select = document.getElementById('jira-project-select');
  select.innerHTML = '<option value="">Loading projects&hellip;</option>';
  try {
    const response = await fetch('/api/jira/projects');
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not load Jira projects.');

    select.innerHTML = '<option value="">Select a project&hellip;</option>';
    data.projects.forEach(p => {
      const option = document.createElement('option');
      option.value = p.key;
      option.textContent = `${p.name} (${p.key})`;
      select.appendChild(option);
    });
  } catch (err) {
    select.innerHTML = '<option value="">Could not load projects</option>';
    document.getElementById('jira-select-error').textContent = err.message;
  }
}

async function onJiraProjectChange() {
  const projectKey = document.getElementById('jira-project-select').value;
  const boardSelect = document.getElementById('jira-board-select');
  const sprintSelect = document.getElementById('jira-sprint-select');

  sprintSelect.innerHTML = '<option value="">Select a board first</option>';
  sprintSelect.disabled = true;

  if (!projectKey) {
    boardSelect.innerHTML = '<option value="">Select a project first</option>';
    boardSelect.disabled = true;
    return;
  }

  boardSelect.innerHTML = '<option value="">Loading boards&hellip;</option>';
  boardSelect.disabled = true;

  try {
    const response = await fetch(`/api/jira/boards?project_key=${encodeURIComponent(projectKey)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not load boards.');

    boardSelect.innerHTML = '<option value="">Select a board&hellip;</option>';
    data.boards.forEach(b => {
      const option = document.createElement('option');
      option.value = b.id;
      option.textContent = b.name;
      boardSelect.appendChild(option);
    });
    boardSelect.disabled = false;
  } catch (err) {
    boardSelect.innerHTML = '<option value="">Could not load boards</option>';
    document.getElementById('jira-select-error').textContent = err.message;
  }
}

async function onJiraBoardChange() {
  const boardId = document.getElementById('jira-board-select').value;
  const sprintSelect = document.getElementById('jira-sprint-select');

  if (!boardId) {
    sprintSelect.innerHTML = '<option value="">Select a board first</option>';
    sprintSelect.disabled = true;
    return;
  }

  sprintSelect.innerHTML = '<option value="">Loading sprints&hellip;</option>';
  sprintSelect.disabled = true;

  try {
    const response = await fetch(`/api/jira/sprints?board_id=${encodeURIComponent(boardId)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not load sprints.');

    sprintSelect.innerHTML = '<option value="">Select a sprint&hellip;</option>';
    data.sprints.forEach(s => {
      const option = document.createElement('option');
      option.value = s.id;
      option.textContent = `${s.name} (${s.state})`;
      option.dataset.name = s.name;
      sprintSelect.appendChild(option);
    });
    sprintSelect.disabled = false;
  } catch (err) {
    sprintSelect.innerHTML = '<option value="">Could not load sprints</option>';
    document.getElementById('jira-select-error').textContent = err.message;
  }
}

async function loadJiraIssues() {
  const sprintSelect = document.getElementById('jira-sprint-select');
  const sprintId = sprintSelect.value;
  const errorBox = document.getElementById('jira-select-error');
  errorBox.textContent = '';

  if (!sprintId) {
    errorBox.textContent = 'Select a project, board, and sprint first.';
    return;
  }

  currentSprintName = sprintSelect.options[sprintSelect.selectedIndex].dataset.name || 'Sprint';

  try {
    const response = await fetch(`/api/jira/sprint-issues?sprint_id=${encodeURIComponent(sprintId)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not load issues.');

    currentSprintIssues = {};
    const listEl = document.getElementById('jira-issue-list');
    listEl.innerHTML = '';

    if (data.issues.length === 0) {
      listEl.innerHTML = '<div class="empty">No issues found in this sprint.</div>';
    }

    data.issues.forEach(issue => {
      currentSprintIssues[issue.key] = issue;
      const row = document.createElement('label');
      row.className = 'jira-issue-row';
      row.innerHTML = `
        <input type="checkbox" checked data-key="${issue.key}">
        <div>
          <div class="jira-issue-title">[${issue.key}] ${issue.summary}</div>
          <div class="jira-issue-sub">${issue.issue_type} &middot; ${issue.status}</div>
        </div>
      `;
      listEl.appendChild(row);
    });

    document.getElementById('jira-task-name').value = `${currentSprintName} report`;
    document.getElementById('jira-step-select').style.display = 'none';
    document.getElementById('jira-step-issues').style.display = 'block';
  } catch (err) {
    errorBox.textContent = err.message;
  }
}

function getCheckedJiraIssues() {
  const checkboxes = document.querySelectorAll('#jira-issue-list input[type="checkbox"]:checked');
  return Array.from(checkboxes).map(cb => currentSprintIssues[cb.dataset.key]);
}

async function generateReportFromJira() {
  const selectedIssues = getCheckedJiraIssues();
  const name = document.getElementById('jira-task-name').value.trim() || `${currentSprintName} report`;

  if (selectedIssues.length === 0) {
    alert('Select at least one ticket first.');
    return;
  }

  document.getElementById('jira-step-issues').style.display = 'none';
  document.getElementById('jira-loading-text').textContent = 'Drafting report from Jira data\u2026';
  document.getElementById('jira-loading').style.display = 'block';

  try {
    const response = await fetch('/api/generate-report-from-jira', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        report_type: REPORT_TYPE,
        sprint_name: currentSprintName,
        issues: selectedIssues,
      }),
    });

    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Something went wrong.');

    document.getElementById('jira-loading').style.display = 'none';
    document.getElementById('jira-result').style.display = 'block';
    document.getElementById('jira-modal-title').textContent = name;

    const textarea = document.getElementById('jira-report-text');
    textarea.value = data.report;
    textarea.readOnly = false;

    const historyNote = document.getElementById('jira-history-note');
    if (data.history_count > 0) {
      historyNote.textContent = `Compared against your last ${data.history_count} ${REPORT_TYPE.toLowerCase()}${data.history_count > 1 ? 's' : ''} to check for trends.`;
      historyNote.style.display = 'flex';
    } else {
      historyNote.style.display = 'none';
    }

    document.getElementById('jira-result-actions').innerHTML = `
      <button class="btn-secondary" onclick="closeJiraModal()">Discard</button>
      <button class="btn-primary" onclick="saveJiraDraft('${escapeForAttrJira(name)}')">Save</button>
    `;

    renderSuggestedClosures(data.suggested_closures || []);
  } catch (err) {
    document.getElementById('jira-loading').style.display = 'none';
    document.getElementById('jira-step-issues').style.display = 'block';
    alert(err.message || 'Something went wrong generating the report. Try again.');
  }
}

function escapeForAttrJira(str) {
  return str.replace(/'/g, "\\'");
}

function renderSuggestedClosures(closures) {
  const section = document.getElementById('jira-closures-section');
  const list = document.getElementById('jira-closures-list');
  document.getElementById('jira-close-results').innerHTML = '';

  if (!closures || closures.length === 0) {
    section.style.display = 'none';
    return;
  }

  section.style.display = 'block';
  list.innerHTML = '';
  closures.forEach(c => {
    const row = document.createElement('label');
    row.className = 'jira-issue-row';
    row.innerHTML = `
      <input type="checkbox" checked data-key="${c.key}">
      <div>
        <div class="jira-issue-title">${c.key}</div>
        <div class="jira-issue-sub">${c.reason || ''}</div>
      </div>
    `;
    list.appendChild(row);
  });
}

async function saveJiraDraft(name) {
  const reportText = document.getElementById('jira-report-text').value.trim();

  if (!reportText) {
    alert('Nothing to save - the draft is empty.');
    return;
  }

  try {
    const response = await fetch('/api/tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, report_type: REPORT_TYPE, report: reportText }),
    });

    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Something went wrong saving.');

    if (typeof addSavedTaskToList === 'function') {
      addSavedTaskToList(data);
    }

    document.getElementById('jira-report-text').readOnly = true;
    document.getElementById('jira-result-actions').innerHTML = `
      <button class="btn-primary" onclick="closeJiraModal()">Done</button>
    `;
  } catch (err) {
    alert(err.message || 'Could not save this report. Try again.');
  }
}

async function closeSelectedJiraTickets() {
  const checkboxes = document.querySelectorAll('#jira-closures-list input[type="checkbox"]:checked');
  const resultsBox = document.getElementById('jira-close-results');
  resultsBox.innerHTML = 'Closing selected tickets\u2026';

  const results = [];
  for (const cb of checkboxes) {
    const key = cb.dataset.key;
    try {
      const response = await fetch('/api/jira/close-issue', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ issue_key: key }),
      });
      const data = await response.json();
      if (!response.ok) {
        results.push(`<div style="color:#e24b4a;">${key}: ${data.error || 'Failed to close'}</div>`);
      } else {
        results.push(`<div style="color:#5cb85c;">${key}: closed (via "${data.transition_used}")</div>`);
      }
    } catch (err) {
      results.push(`<div style="color:#e24b4a;">${key}: ${err.message}</div>`);
    }
  }

  resultsBox.innerHTML = results.join('');
}
