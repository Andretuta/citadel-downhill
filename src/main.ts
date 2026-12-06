// Boot: WebGPU check, then start the game loop.
import { Game } from './app/Game';
import { telemetry } from './debug/telemetry';

const canvas = document.getElementById('game') as HTMLCanvasElement;
const hud = document.getElementById('hud') as HTMLElement;

addEventListener('error', (e) => telemetry.errors.push('error: ' + e.message));
addEventListener('unhandledrejection', (e) => telemetry.errors.push('rejection: ' + String((e as PromiseRejectionEvent).reason)));

const game = new Game(canvas, hud);
(window as unknown as { __game: Game }).__game = game;
game.boot().catch((e) => {
  console.error(e);
  telemetry.errors.push('boot: ' + (e as Error).message);
  hud.innerHTML = `<div class="nogpu">Citadel Downhill needs a browser with WebGPU.<br><small>${(e as Error).message}</small></div>`;
});
