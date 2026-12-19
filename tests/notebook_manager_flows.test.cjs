const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

test('Notebook Manager classic scripts share a scope without initialization errors', () => {
  const root = path.join(__dirname, '..');
  const loader = fs.readFileSync(path.join(root, 'static/js/core/lazy_loader.js'), 'utf8');
  const list = loader.split("'notebook-manager': [")[1].split('].map(')[0];
  const files = [...list.matchAll(/'([^']+\.js)(?:\?[^']*)?'/g)].map(m => m[1].slice(1));
  assert.ok(files.length > 10);
  const document = { getElementById: () => null, querySelectorAll: () => [], querySelector: () => null,
    addEventListener() {} };
  const context = { document, console, setTimeout, clearTimeout, Date, Map, Set, WeakMap, URL,
    addEventListener() {}, localStorage: { getItem: () => null } };
  context.window = context;
  vm.createContext(context);
  for (const file of files) {
    vm.runInContext(fs.readFileSync(path.join(root, file), 'utf8'), context, { filename: file });
  }
});

function context() {
  const sandbox = { nmState: { notebookUrl: 'notebook', data: {} }, setTimeout, Date,
    formatApiError: data => data.detail || 'Błąd', renderNmWorkspace() {} };
  vm.createContext(sandbox);
  for (const file of ['task_status.js', 'artifact_viewers.js']) {
    vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/js/nm', file), 'utf8'), sandbox);
  }
  return sandbox;
}

test('NLM without local media is identified', () => {
  const c = context();
  assert.equal(c.nmArtifactNeedsNotebook({ source_origin: 'NotebookLM', artifact_type: 'audio_overview' }), true);
  assert.equal(c.nmArtifactNeedsNotebook({ source_origin: 'NotebookLM', artifact_type: 'audio_overview', media_url: '/media/a.wav' }), false);
  assert.equal(c.nmArtifactNeedsNotebook({ source_origin: 'Własny', artifact_type: 'report', payload: { markdown: 'text' } }), false);
});

test('queued chat returns the actual answer', async () => {
  const c = context();
  c.setTimeout = resolve => resolve();
  c.fetch = async url => ({ ok: true, json: async () => url.includes('remote-tasks')
    ? { status: 'completed', result: { chat: { chat_history: [{ role: 'assistant', text: 'Odpowiedź' }] } } }
    : { queued: true, job_id: 'rjob_test' } });
  assert.equal(await c.askNmMediaQuestion({ title: 'Film' }, 75, 'Dlaczego?'), 'Odpowiedź');
});

test('failed remote job surfaces its message', async () => {
  const c = context();
  c.setTimeout = resolve => resolve();
  c.fetch = async () => ({ ok: true, json: async () => ({ status: 'failed', message: 'Błąd workera' }) });
  await assert.rejects(c.waitNmResponse({ queued: true, job_id: 'rjob_test' }), /Błąd workera/);
});
