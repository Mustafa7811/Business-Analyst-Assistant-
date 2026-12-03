mermaid.initialize({ startOnLoad: false, theme: "dark", securityLevel: "loose" });

let diagrams = window.__INITIAL_DIAGRAMS__ || [];
let renderCounter = 0;

function renderDiagramList() {
  const list = document.getElementById('diagram-list');
  list.innerHTML = '';

  if (diagrams.length === 0) {
    list.innerHTML = '<div class="empty">No diagrams yet. Click "+ New Diagram" to create one.</div>';
    return;
  }

  diagrams.forEach(d => {
    const row = document.createElement('div');
    row.className = 'task-row';
    row.innerHTML = `
      <div>
        <div class="task-title">${d.name}</div>
        <div class="task-sub">Sequence diagram</div>
      </div>
      <div class="task-right">
        <div class="task-date">${d.date}</div>
        <button class="btn-delete-task" title="Delete diagram" data-id="${d.id}">
          <svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 7 20 7"/><path d="M9 7V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v3"/><path d="M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
        </button>
      </div>
    `;
    row.onclick = () => showExistingDiagram(d);
    const deleteBtn = row.querySelector('.btn-delete-task');
    deleteBtn.onclick = (event) => {
      event.stopPropagation();
      deleteDiagram(d.id);
    };
    list.appendChild(row);
  });
}

async function showExistingDiagram(d) {
  openModal();
  document.getElementById('modal-title').textContent = d.name;
  document.getElementById('modal-form').style.display = 'none';
  document.getElementById('modal-loading').style.display = 'none';
  document.getElementById('modal-result').style.display = 'block';
  document.getElementById('diagram-code').textContent = d.mermaid_code;
  await renderMermaidInto('diagram-preview', d.mermaid_code);
}

function openModal() {
  document.getElementById('modal-overlay').classList.add('open');
  document.getElementById('modal-title').textContent = 'New sequence diagram';
  document.getElementById('modal-form').style.display = 'block';
  document.getElementById('modal-loading').style.display = 'none';
  document.getElementById('modal-result').style.display = 'none';
  document.getElementById('diagram-name').value = '';
  document.getElementById('diagram-description').value = '';
}

function closeModal() {
  document.getElementById('modal-overlay').classList.remove('open');
}

function cleanupStrayMermaidNodes() {
  document.querySelectorAll('body > *').forEach(el => {
    const isOurContainer = el.id === 'diagram-preview' || el.contains(document.getElementById('diagram-preview'));
    const looksLikeMermaidArtifact = el.id && el.id.toLowerCase().includes('mermaid');
    if (looksLikeMermaidArtifact && !isOurContainer) {
      el.remove();
    }
  });
}

async function renderMermaidInto(elementId, code) {
  const container = document.getElementById(elementId);
  cleanupStrayMermaidNodes();
  try {
    renderCounter += 1;
    const { svg } = await mermaid.render(`mermaid-diagram-${renderCounter}`, code);
    container.innerHTML = svg;
  } catch (err) {
    container.innerHTML = `<div style="color:#e24b4a; font-size:13px;">Could not render this diagram: ${err.message || err}</div>`;
  } finally {
    cleanupStrayMermaidNodes();
  }
}

async function generateDiagram() {
  const name = document.getElementById('diagram-name').value.trim() || 'Untitled diagram';
  const description = document.getElementById('diagram-description').value.trim();

  if (!description) {
    alert('Describe the flow you want diagrammed first.');
    return;
  }

  document.getElementById('modal-form').style.display = 'none';
  document.getElementById('modal-loading').style.display = 'block';

  try {
    const response = await fetch('/api/generate-diagram', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, description })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || 'Something went wrong.');
    }

    diagrams.unshift(data);
    renderDiagramList();

    document.getElementById('modal-loading').style.display = 'none';
    document.getElementById('modal-result').style.display = 'block';
    document.getElementById('diagram-code').textContent = data.mermaid_code;
    document.getElementById('modal-title').textContent = data.name;
    await renderMermaidInto('diagram-preview', data.mermaid_code);
  } catch (err) {
    document.getElementById('modal-loading').style.display = 'none';
    document.getElementById('modal-form').style.display = 'block';
    alert(err.message || 'Something went wrong generating the diagram. Try again.');
  }
}

async function deleteDiagram(diagramId) {
  if (!confirm('Delete this diagram? This can\'t be undone.')) {
    return;
  }

  try {
    const response = await fetch(`/api/diagrams/${diagramId}`, { method: 'DELETE' });
    if (!response.ok) {
      throw new Error('Delete failed.');
    }
    diagrams = diagrams.filter(d => d.id !== diagramId);
    renderDiagramList();
  } catch (err) {
    alert('Could not delete this diagram. Try again.');
  }
}

function copyDiagramCode() {
  const code = document.getElementById('diagram-code').textContent;
  navigator.clipboard.writeText(code);
}

renderDiagramList();
