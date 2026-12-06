// Recorded-sample layer. Every sound in the game is a real recording listed here; there is no
// synthesis anywhere in src/audio. A missing manifest entry, a failed fetch or an undecodable file
// leaves that slot silent.
//
// Two ways samples arrive:
//  1. public/assets/audio/manifest.json: curated CC0 / public-domain world and bike recordings,
//     each with its source and licence (also listed in public/assets/audio/CREDITS.md).
//  2. public/assets/audio/ui/: a drop-in folder for a UI sound pack. Any file whose name starts with
//     a slot name is picked up at build/dev time with no code or manifest change:
//        hover.ogg, click.wav, confirm.mp3, callout.ogg, tierUp.ogg, driftBoost.ogg, lineBank.ogg,
//        finish.ogg, transition.ogg (run start / restart), thread.ogg (threading a gap)
//     Variants (click_01.ogg, UI_Click-2.wav, ui/click/soft.ogg) round-robin. Names are matched
//     case-insensitively; see UI_SLOTS for the aliases each slot accepts (e.g. "select" -> confirm).

export type UiSlot = 'hover' | 'click' | 'confirm' | 'callout' | 'tierUp' | 'driftBoost' | 'lineBank' | 'finish' | 'transition' | 'thread';

/** Filename prefixes (lower case, separators stripped) that map to each UI slot. */
export const UI_SLOTS: Record<UiSlot, string[]> = {
  hover: ['hover', 'highlight', 'focus', 'rollover', 'tick'],
  click: ['click', 'press', 'tap', 'button'],
  confirm: ['confirm', 'select', 'accept', 'start', 'enter'],
  callout: ['callout', 'notify', 'notification', 'popup', 'toast', 'alert'],
  tierUp: ['tierup', 'levelup', 'upgrade', 'powerup', 'tier'],
  driftBoost: ['driftboost', 'boost', 'whoosh', 'dash', 'swoosh'],
  lineBank: ['linebank', 'combo', 'cashin', 'bank'],
  finish: ['finish', 'complete', 'success', 'win', 'victory', 'fanfare'],
  transition: ['transition', 'wipe', 'swipe'],
  thread: ['thread', 'flyby', 'passby'],
};

/**
 * The drop-in folder, enumerated at build time. Only the keys are used (the lazy importers are
 * never called, so Vite tree-shakes them and the files are served once, from public/).
 */
const UI_FILES = Object.keys(import.meta.glob('/public/assets/audio/ui/**/*.{ogg,mp3,wav,m4a,opus,flac,webm,aac}'));

export interface SampleEntry {
  /** Paths relative to public/assets/audio/. Several files = round-robin variations. */
  files: string[];
  gain?: number;
  loop?: boolean;
  /** For rate-mapped loops (e.g. a freehub recording): the event rate in the file, in Hz. */
  baseRate?: number;
  license?: string;
  source?: string;
  author?: string;
}

interface Loaded { buffers: AudioBuffer[]; entry: SampleEntry; next: number }

const base = () => (import.meta.env.BASE_URL || '/') + 'assets/audio/';

export class SampleBank {
  private map = new Map<string, Loaded>();
  /** Keys whose files failed to load or decode (for the debug report). */
  readonly failed: string[] = [];
  ready = false;
  private listeners: (() => void)[] = [];

  /**
   * Classify the drop-in folder into slots (static so the harness can test it). A file in a
   * subfolder named after a slot (ui/click/whatever.wav) belongs to that slot; otherwise the file
   * name decides, after stripping pack prefixes like "UI_" or "sfx-". Prefix matches beat
   * substring matches; the longest alias wins. At most 8 variations per slot are loaded.
   */
  static classifyUi(paths: string[]): Record<string, string[]> {
    const out: Record<string, string[]> = {};
    const norm = (x: string) => x.toLowerCase().replace(/[\s_\-.]+/g, '');
    const slots = Object.keys(UI_SLOTS) as UiSlot[];
    const match = (name: string, prefixOnly: boolean): UiSlot | null => {
      let best: UiSlot | null = null, bestLen = 0;
      for (const slot of slots) for (const alias of UI_SLOTS[slot]) {
        const hit = prefixOnly ? name.startsWith(alias) : name.includes(alias);
        if (hit && alias.length > bestLen) { best = slot; bestLen = alias.length; }
      }
      return best;
    };
    for (const p of paths) {
      const rel = p.replace(/^.*\/assets\/audio\/ui\//, '');
      const parts = rel.split('/');
      let slot: UiSlot | null = parts.length > 1 ? match(norm(parts[0]), true) : null;
      if (!slot) {
        const name = norm(parts[parts.length - 1].replace(/\.[^.]+$/, '')).replace(/^(ui|sfx|snd|sound|menu|game)+/, '');
        slot = match(name, true) ?? match(name, false);
      }
      if (slot) (out['ui/' + slot] ??= []).push(p);
    }
    for (const k in out) out[k] = out[k].sort().slice(0, 8);
    return out;
  }

  onReady(fn: () => void) { if (this.ready) fn(); else this.listeners.push(fn); }

  async load(ctx: BaseAudioContext): Promise<void> {
    const jobs: Promise<void>[] = [];
    // 1. UI drop-in folder
    const ui = SampleBank.classifyUi(UI_FILES);
    for (const key in ui) {
      const urls = ui[key].map((p) => (import.meta.env.BASE_URL || '/') + p.replace(/^\/public\//, '').split('/').map(encodeURIComponent).join('/'));
      jobs.push(this.loadKey(ctx, key, { files: urls, gain: 0.8 }, true));
    }
    // 2. curated manifest
    try {
      const res = await fetch(base() + 'manifest.json', { cache: 'no-cache' });
      if (res.ok) {
        const m = (await res.json()) as { samples?: Record<string, SampleEntry> };
        for (const key in m.samples ?? {}) {
          const e = m.samples![key];
          if (e && Array.isArray(e.files) && e.files.length) jobs.push(this.loadKey(ctx, key, e, false));
        }
      }
    } catch { /* offline or no manifest: those slots stay silent */ }
    await Promise.all(jobs);
    this.ready = true;
    for (const fn of this.listeners) fn();
    this.listeners.length = 0;
  }

  private async loadKey(ctx: BaseAudioContext, key: string, entry: SampleEntry, absolute: boolean) {
    const buffers: AudioBuffer[] = [];
    await Promise.all(entry.files.map(async (f) => {
      try {
        const res = await fetch(absolute ? f : base() + f);
        if (!res.ok) return;
        const data = await res.arrayBuffer();
        const buf = await ctx.decodeAudioData(data);
        if (buf.length > 0) buffers.push(buf);
      } catch { /* undecodable: skip */ }
    }));
    if (buffers.length) this.map.set(key, { buffers, entry, next: 0 });
    else this.failed.push(key);
  }

  has(key: string) { return this.map.has(key); }
  meta(key: string): SampleEntry | undefined { return this.map.get(key)?.entry; }
  /** Next variation (round robin, with a random start so repeats don't line up). */
  pick(key: string): AudioBuffer | null {
    const l = this.map.get(key);
    if (!l) return null;
    if (l.next === 0 && l.buffers.length > 1) l.next = Math.floor(Math.random() * l.buffers.length);
    const b = l.buffers[l.next % l.buffers.length];
    l.next++;
    return b;
  }
  keys() { return [...this.map.keys()]; }
  /** Debug summary: key -> variation count, plus failures. */
  report() {
    const o: Record<string, number> = {};
    for (const [k, l] of this.map) o[k] = l.buffers.length;
    return { loaded: o, failed: [...this.failed], uiFiles: UI_FILES.length };
  }
}
