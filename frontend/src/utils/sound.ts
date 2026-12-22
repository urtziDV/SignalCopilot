// Web Audio API synthesizer for industrial feedback (no external audio assets needed).

class IndustrialSound {
  private ctx: AudioContext | null = null;
  private enabled = true;

  public setEnabled(val: boolean): void {
    this.enabled = val;
  }

  public isEnabled(): boolean {
    return this.enabled;
  }

  public unlock(): void {
    if (typeof window === 'undefined') return;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => undefined);
    }
  }

  private tone(freq: number, durationMs: number, type: OscillatorType = 'sine', delayMs = 0, gainPeak = 0.16): void {
    if (!this.enabled) return;
    this.unlock();
    if (!this.ctx || this.ctx.state !== 'running') return;

    const start = this.ctx.currentTime + delayMs / 1000;
    const end = start + durationMs / 1000;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, start);
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(gainPeak, start + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, end);
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start(start);
    osc.stop(end + 0.02);
  }

  public playRisingBeep(): void {
    this.tone(880, 90, 'triangle', 0, 0.15);
  }

  public playFallingBeep(): void {
    this.tone(520, 80, 'sine', 0, 0.1);
  }

  public playCrossWireAlert(): void {
    this.tone(330, 140, 'sawtooth', 0, 0.16);
    this.tone(240, 220, 'sawtooth', 160, 0.18);
  }

  public playOkChime(): void {
    this.tone(660, 75, 'sine', 0, 0.12);
    this.tone(990, 110, 'sine', 80, 0.12);
  }

  public playStopAll(): void {
    this.tone(220, 200, 'square', 0, 0.12);
  }
}

export const sound = new IndustrialSound();
