    class SoundFXEngine {
      constructor() {
        this.ctx = null;
        this.lastStepAt = 0;
        const savedEnabled = localStorage.getItem('avf_sound_enabled');
        this.enabled = savedEnabled === null ? true : savedEnabled !== 'false';
        const savedVol = parseFloat(localStorage.getItem('avf_sound_volume'));
        this.volume = Number.isFinite(savedVol) ? Math.max(0, Math.min(1, savedVol)) : 0.6;
        this._bindUnlock();
      }

      _bindUnlock() {
        const unlock = () => {
          try {
            const ctx = this._ensureContext();
            if (ctx && ctx.state === 'suspended') {
              ctx.resume().catch(() => {});
            }
          } catch {}
        };
        window.addEventListener('pointerdown', unlock, { passive: true });
        window.addEventListener('keydown', unlock, { passive: true });
      }

      _ensureContext() {
        if (!this.ctx) {
          const AudioCtx = window.AudioContext || window.webkitAudioContext;
          if (!AudioCtx) return null;
          this.ctx = new AudioCtx();
        }
        if (this.ctx.state === 'suspended') {
          this.ctx.resume().catch(() => {});
        }
        return this.ctx;
      }

      setEnabled(flag) {
        this.enabled = Boolean(flag);
        localStorage.setItem('avf_sound_enabled', String(this.enabled));
        this.syncControls();
      }

      setVolume(val01) {
        const clamped = Math.max(0, Math.min(1, Number(val01)));
        this.volume = Number.isFinite(clamped) ? clamped : 0.6;
        localStorage.setItem('avf_sound_volume', this.volume.toFixed(2));
        this.syncControls();
      }

      syncControls() {
        const topBtn = document.getElementById('sound-toggle-btn');
        if (topBtn) {
          topBtn.textContent = this.enabled ? '🔊' : '🔇';
          topBtn.setAttribute('aria-pressed', String(this.enabled));
          topBtn.className = this.enabled
            ? 'ui-smooth h-10 w-10 inline-flex items-center justify-center rounded-[10px] border border-amber-400/40 bg-amber-500/15 text-sm text-amber-300 hover:bg-amber-500/25'
            : 'ui-smooth h-10 w-10 inline-flex items-center justify-center rounded-[10px] border hairline bg-control text-sm text-muted hover:text-ink';
        }
        const chk = document.getElementById('settings-sound-enabled');
        if (chk) chk.checked = this.enabled;
        const slider = document.getElementById('settings-sound-volume');
        const valEl = document.getElementById('settings-sound-volume-val');
        const pct = Math.round(this.volume * 100);
        if (slider) {
          slider.value = String(pct);
          if (typeof updateRangeTrack === 'function') updateRangeTrack(slider);
        }
        if (valEl) valEl.textContent = `${pct}%`;
      }

      _canPlay() {
        return this.enabled && this.volume > 0.001;
      }

      playStart() {
        if (!this._canPlay()) return;
        const ctx = this._ensureContext();
        if (!ctx) return;
        const now = ctx.currentTime;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(440, now);
        osc.frequency.exponentialRampToValueAtTime(620, now + 0.09);
        gain.gain.setValueAtTime(0.0001, now);
        gain.gain.linearRampToValueAtTime(0.24 * this.volume, now + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.09);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.095);
      }

      playStep(force = false) {
        if (!this._canPlay()) return;
        const nowMs = Date.now();
        if (!force && nowMs - this.lastStepAt < 2000) return;
        this.lastStepAt = nowMs;
        const ctx = this._ensureContext();
        if (!ctx) return;
        const now = ctx.currentTime;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(880, now);
        gain.gain.setValueAtTime(0.0001, now);
        gain.gain.linearRampToValueAtTime(0.22 * this.volume, now + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.22);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.23);
      }

      playSuccess() {
        if (!this._canPlay()) return;
        const ctx = this._ensureContext();
        if (!ctx) return;
        const now = ctx.currentTime;
        const notes = [
          { freq: 523.25, delay: 0.0, dur: 0.22, type: 'triangle' },
          { freq: 659.25, delay: 0.09, dur: 0.24, type: 'triangle' },
          { freq: 783.99, delay: 0.18, dur: 0.28, type: 'sine' },
          { freq: 1046.5, delay: 0.28, dur: 0.37, type: 'sine' },
        ];
        notes.forEach((n) => {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          const t0 = now + n.delay;
          osc.type = n.type;
          osc.frequency.setValueAtTime(n.freq, t0);
          gain.gain.setValueAtTime(0.0001, t0);
          gain.gain.linearRampToValueAtTime(0.24 * this.volume, t0 + 0.018);
          gain.gain.exponentialRampToValueAtTime(0.0001, t0 + n.dur);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(t0);
          osc.stop(t0 + n.dur + 0.01);
        });
      }

      playError() {
        if (!this._canPlay()) return;
        const ctx = this._ensureContext();
        if (!ctx) return;
        const now = ctx.currentTime;
        const tones = [
          { freq: 220, delay: 0.0, dur: 0.18 },
          { freq: 165, delay: 0.19, dur: 0.21 },
        ];
        tones.forEach((t) => {
          const osc = ctx.createOscillator();
          const filter = ctx.createBiquadFilter();
          const gain = ctx.createGain();
          const t0 = now + t.delay;
          osc.type = 'sawtooth';
          osc.frequency.setValueAtTime(t.freq, t0);
          filter.type = 'lowpass';
          filter.frequency.setValueAtTime(680, t0);
          gain.gain.setValueAtTime(0.0001, t0);
          gain.gain.linearRampToValueAtTime(0.22 * this.volume, t0 + 0.016);
          gain.gain.exponentialRampToValueAtTime(0.0001, t0 + t.dur);
          osc.connect(filter);
          filter.connect(gain);
          gain.connect(ctx.destination);
          osc.start(t0);
          osc.stop(t0 + t.dur + 0.01);
        });
      }

      requestNotificationPermission() {
        try {
          if ('Notification' in window && Notification.permission === 'default') {
            Notification.requestPermission().catch(() => {});
          }
        } catch {}
      }

      notifyIfHidden(title, body) {
        try {
          if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
            new Notification(title, { body });
          }
        } catch {}
      }
    }

    const SoundFX = new SoundFXEngine();
    window.SoundFX = SoundFX;

    document.getElementById('sound-toggle-btn')?.addEventListener('click', () => {
      SoundFX.setEnabled(!SoundFX.enabled);
      if (SoundFX.enabled) SoundFX.playStart();
    });
    document.getElementById('settings-sound-enabled')?.addEventListener('change', (ev) => {
      SoundFX.setEnabled(Boolean(ev.target.checked));
    });
    document.getElementById('settings-sound-volume')?.addEventListener('input', (ev) => {
      SoundFX.setVolume(parseFloat(ev.target.value || '60') / 100);
    });
    document.getElementById('sound-test-step-btn')?.addEventListener('click', () => SoundFX.playStep(true));
    document.getElementById('sound-test-success-btn')?.addEventListener('click', () => SoundFX.playSuccess());
    document.getElementById('sound-test-error-btn')?.addEventListener('click', () => SoundFX.playError());

