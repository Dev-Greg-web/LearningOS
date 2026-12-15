/* Fiszki Native Neural TTS Controller (edge-tts + SHA-256 cache + speechSynthesis fallback) */
(function () {
  const PREFS_KEY = 'learning_os_fiszki_tts_prefs_v1';
  const VOICES = {
    UK: 'en-GB-SoniaNeural',
    US: 'en-US-AndrewNeural',
  };

  let activeAudio = null;
  let playSeq = 0;
  const urlCache = new Map();

  function loadPrefs() {
    try {
      const raw = localStorage.getItem(PREFS_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      const voice = parsed.voice === VOICES.US ? VOICES.US : VOICES.UK;
      return { voice, autoPlay: Boolean(parsed.autoPlay) };
    } catch {
      return { voice: VOICES.UK, autoPlay: false };
    }
  }

  function savePrefs(prefs) {
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
    } catch {
      // Ignore storage quota errors
    }
  }

  const prefs = loadPrefs();

  function stop() {
    playSeq += 1;
    if (activeAudio) {
      try {
        activeAudio.pause();
        activeAudio.currentTime = 0;
      } catch {
        // Ignore audio reset errors
      }
      activeAudio = null;
    }
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  }

  function pickBrowserVoice(targetVoice) {
    if (!('speechSynthesis' in window)) return null;
    const voices = window.speechSynthesis.getVoices() || [];
    const wantLang = targetVoice === VOICES.US ? 'en-us' : 'en-gb';
    return (
      voices.find((v) => v.lang && v.lang.toLowerCase().replace('_', '-') === wantLang) ||
      voices.find((v) => v.lang && v.lang.toLowerCase().startsWith('en')) ||
      null
    );
  }

  function fallbackSpeak(text, speed, targetVoice) {
    if (!('speechSynthesis' in window) || !text) return;
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(text);
    const chosen = pickBrowserVoice(targetVoice);
    if (chosen) utt.voice = chosen;
    utt.lang = targetVoice === VOICES.US ? 'en-US' : 'en-GB';
    utt.rate = Math.max(0.5, Math.min(1.5, Number(speed || 1.0)));
    window.speechSynthesis.speak(utt);
  }

  async function playUrl(audioUrl, seq, text, speed, targetVoice) {
    if (seq !== playSeq) return;
    const audio = new Audio(audioUrl);
    activeAudio = audio;
    try {
      await audio.play();
    } catch {
      if (seq === playSeq) fallbackSpeak(text, speed, targetVoice);
    }
  }

  async function speak(text, speed = 1.0) {
    const clean = String(text || '').trim();
    if (!clean) return;
    stop();
    const seq = playSeq;
    const targetVoice = prefs.voice;
    const clampedSpeed = Math.round(Math.max(0.5, Math.min(1.5, Number(speed || 1.0))) * 100) / 100;
    const cacheKey = `${targetVoice}:${clampedSpeed.toFixed(2)}:${clean}`;

    if (urlCache.has(cacheKey)) {
      await playUrl(urlCache.get(cacheKey), seq, clean, clampedSpeed, targetVoice);
      return;
    }

    try {
      const res = await fetch('/api/learning/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: clean, voice: targetVoice, speed: clampedSpeed }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (seq !== playSeq) return;
      if (data && data.ok && data.audio_url && !data.fallback) {
        urlCache.set(cacheKey, data.audio_url);
        await playUrl(data.audio_url, seq, clean, clampedSpeed, targetVoice);
        return;
      }
      fallbackSpeak(clean, clampedSpeed, targetVoice);
    } catch {
      if (seq === playSeq) fallbackSpeak(clean, clampedSpeed, targetVoice);
    }
  }

  window.FiszkiTts = {
    VOICES,
    getVoice() {
      return prefs.voice;
    },
    setVoice(voiceId) {
      prefs.voice = voiceId === VOICES.US ? VOICES.US : VOICES.UK;
      savePrefs(prefs);
    },
    getAutoPlay() {
      return prefs.autoPlay;
    },
    toggleAutoPlay() {
      prefs.autoPlay = !prefs.autoPlay;
      savePrefs(prefs);
      return prefs.autoPlay;
    },
    speak,
    stop,
  };
})();
