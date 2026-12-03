let tasks = window.__INITIAL_TASKS__ || [];
const REPORT_TYPE = window.__REPORT_TYPE__;

function renderTasks() {
  const list = document.getElementById('workbench-list');
  list.innerHTML = '';

  if (tasks.length === 0) {
    list.innerHTML = '<div class="empty">No reports yet. Click "+ New Task" to draft one.</div>';
    return;
  }

  tasks.forEach(t => {
    const row = document.createElement('div');
    row.className = 'task-row';
    const statusClass = t.status === 'done' ? 'done' : t.status === 'review' ? 'review' : 'active';
    const statusLabel = t.status === 'done' ? 'Draft ready' : t.status === 'review' ? 'In review' : 'Generating';
    row.innerHTML = `
      <div>
        <div class="task-title">${t.name}</div>
        <div class="task-sub">${REPORT_TYPE}</div>
      </div>
      <div class="task-right">
        <div class="task-avatar">AI</div>
        <div class="status-pill ${statusClass}"><span class="sdot"></span>${statusLabel}</div>
        <div class="task-date">${t.date}</div>
        <button class="btn-delete-task" title="Delete task" data-id="${t.id}">
          <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 7 20 7"/><path d="M9 7V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v3"/><path d="M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
        </button>
      </div>
    `;
    if (t.report) {
      row.onclick = () => showExistingReport(t);
    }
    const deleteBtn = row.querySelector('.btn-delete-task');
    deleteBtn.onclick = (event) => {
      event.stopPropagation();
      deleteTask(t.id);
    };
    list.appendChild(row);
  });
}

function showExistingReport(t) {
  openModal();
  document.getElementById('modal-title').textContent = t.name;
  document.getElementById('modal-form').style.display = 'none';
  document.getElementById('modal-loading').style.display = 'none';
  document.getElementById('modal-result').style.display = 'block';

  const textarea = document.getElementById('report-text');
  textarea.value = t.report;
  textarea.readOnly = true;

  document.getElementById('history-note').style.display = 'none';

  document.getElementById('result-actions').innerHTML = `
    <button class="btn-secondary" onclick="copyReport()">Copy text</button>
    <button class="btn-primary" onclick="closeModal()">Done</button>
  `;
}

function openModal() {
  document.getElementById('modal-overlay').classList.add('open');
  document.getElementById('modal-title').textContent = `New ${REPORT_TYPE.toLowerCase()}`;
  document.getElementById('modal-form').style.display = 'block';
  document.getElementById('modal-loading').style.display = 'none';
  document.getElementById('modal-result').style.display = 'none';
  document.getElementById('task-name').value = '';
  document.getElementById('task-notes').value = '';
  document.getElementById('history-note').style.display = 'none';
}

function closeModal() {
  document.getElementById('modal-overlay').classList.remove('open');
}

async function generateReport() {
  const name = document.getElementById('task-name').value.trim() || 'Untitled task';
  const notes = document.getElementById('task-notes').value.trim();

  if (!notes) {
    alert('Add some raw notes or test data first.');
    return;
  }

  document.getElementById('modal-form').style.display = 'none';
  document.getElementById('modal-loading').style.display = 'block';

  try {
    const response = await fetch('/api/generate-report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ report_type: REPORT_TYPE, notes })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || 'Something went wrong.');
    }

    document.getElementById('modal-loading').style.display = 'none';
    document.getElementById('modal-result').style.display = 'block';
    document.getElementById('modal-title').textContent = name;

    const textarea = document.getElementById('report-text');
    textarea.value = data.report;
    textarea.readOnly = false;

    const historyNote = document.getElementById('history-note');
    if (data.history_count > 0) {
      historyNote.textContent = `Compared against your last ${data.history_count} ${REPORT_TYPE.toLowerCase()}${data.history_count > 1 ? 's' : ''} to check for trends.`;
      historyNote.style.display = 'flex';
    } else {
      historyNote.style.display = 'none';
    }

    document.getElementById('result-actions').innerHTML = `
      <button class="btn-secondary" onclick="closeModal()">Discard</button>
      <button class="btn-primary" onclick="saveDraft('${escapeForAttr(name)}')">Save</button>
    `;
  } catch (err) {
    document.getElementById('modal-loading').style.display = 'none';
    document.getElementById('modal-form').style.display = 'block';
    alert(err.message || 'Something went wrong generating the report. Try again.');
  }
}

function escapeForAttr(str) {
  return str.replace(/'/g, "\\'");
}

async function saveDraft(name) {
  const reportText = document.getElementById('report-text').value.trim();

  if (!reportText) {
    alert('Nothing to save - the draft is empty.');
    return;
  }

  try {
    const response = await fetch('/api/tasks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, report_type: REPORT_TYPE, report: reportText })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || 'Something went wrong saving.');
    }

    tasks.unshift(data);
    renderTasks();
    closeModal();
  } catch (err) {
    alert(err.message || 'Could not save this report. Try again.');
  }
}

async function deleteTask(taskId) {
  if (!confirm('Delete this task? This can\'t be undone.')) {
    return;
  }

  try {
    const response = await fetch(`/api/tasks/${taskId}`, { method: 'DELETE' });
    if (!response.ok) {
      throw new Error('Delete failed.');
    }
    tasks = tasks.filter(t => t.id !== taskId);
    renderTasks();
  } catch (err) {
    alert('Could not delete this task. Try again.');
  }
}

function copyReport() {
  const text = document.getElementById('report-text').value;
  navigator.clipboard.writeText(text);
}

// Called by jira_import.js after a report generated from Jira data is saved,
// so it shows up in this page's list immediately without a refresh.
function addSavedTaskToList(task) {
  tasks.unshift(task);
  renderTasks();
}

renderTasks();
