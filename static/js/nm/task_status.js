    async function readNmResponse(response) {
      const data = await response.json();
      if (!response.ok) throw new Error('HTTP ' + response.status + ': ' + formatApiError(data));
      return data;
    }

    async function waitNmResponse(data, onStatus = () => {}) {
      if (!data.queued) return data;
      const deadline = Date.now() + 600000;
      while (Date.now() < deadline) {
        onStatus('Oczekiwanie na lokalnego workera…');
        await new Promise(resolve => setTimeout(resolve, 1500));
        const job = await readNmResponse(await fetch('/api/notebook-manager/remote-tasks/' + encodeURIComponent(data.job_id)));
        if (job.status === 'failed') throw new Error(job.message || 'Zadanie workera nie powiodło się.');
        if (job.status === 'completed') return job.result;
      }
      throw new Error('Przekroczono czas oczekiwania na workera.');
    }

    async function waitNmStudioTask(task, onStatus) {
      const result = await waitNmResponse(task, onStatus);
      if (result.artifact) return result.artifact;
      let current = result;
      const deadline = Date.now() + 600000;
      while (!['completed', 'failed'].includes(current.status)) {
        if (!current.task_id || Date.now() >= deadline) throw new Error('Brak wyniku zadania Studio lub przekroczono czas oczekiwania.');
        onStatus(current.message || 'Generowanie…');
        await new Promise(resolve => setTimeout(resolve, 1500));
        current = await readNmResponse(await fetch('/api/notebook-manager/studio/tasks/' + encodeURIComponent(current.task_id)));
      }
      if (current.status === 'failed') throw new Error(current.message || 'Generowanie nie powiodło się.');
      return current;
    }

    async function askNmMediaQuestion(art, seconds, question, onStatus) {
      const time = String(Math.floor(seconds / 60)).padStart(2, '0') + ':' + String(seconds % 60).padStart(2, '0');
      const response = await fetch('/api/notebook-manager/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notebook_url: nmState.notebookUrl, prompt: '[Artefakt: ' + (art.title || 'Odtwarzacz') + ', czas ' + time + '] ' + question }),
      });
      const data = await waitNmResponse(await readNmResponse(response), onStatus);
      const state = data.chat || data;
      const reply = (state.chat_history || []).filter(m => m.role === 'assistant').pop();
      if (!reply?.text) throw new Error('NotebookLM nie zwrócił odpowiedzi tekstowej.');
      nmState.data = state;
      renderNmWorkspace();
      return reply.text;
    }
