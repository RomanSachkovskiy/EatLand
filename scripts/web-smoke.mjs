import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { createReadStream } from 'node:fs';
import { mkdtemp, readFile, rm, stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { extname, join, resolve, sep } from 'node:path';
import { setTimeout as pause } from 'node:timers/promises';

if ('EATLAND_SIGNING_BUNDLE_V1' in process.env || 'MOON_SIGNING_BUNDLE_V1' in process.env) {
  throw new Error('Use a build task without the signing bundle binding.');
}

const root = resolve(process.argv[2] ?? 'apps/eatland/build/web');
await stat(join(root, 'index.html'));
const mime = {
  '.html': 'text/html', '.js': 'application/javascript', '.json': 'application/json',
  '.wasm': 'application/wasm', '.png': 'image/png', '.woff2': 'font/woff2',
};
const server = createServer(async (request, response) => {
  try {
    const pathname = new URL(request.url, 'http://localhost').pathname;
    const file = resolve(root, `.${pathname === '/' ? '/index.html' : pathname}`);
    if (!file.startsWith(root + sep) || !(await stat(file)).isFile()) {
      response.writeHead(404).end();
      return;
    }
    response.setHeader('content-type', mime[extname(file)] ?? 'application/octet-stream');
    const stream = createReadStream(file);
    stream.on('error', () => response.destroy());
    stream.pipe(response);
  } catch {
    response.writeHead(404).end();
  }
});
const loopback = '127.0.0.1';
const profile = await mkdtemp(join(tmpdir(), 'eatland-web-'));
let browser;
let socket;

try {
  server.listen(0, loopback);
  await once(server, 'listening');
  browser = spawn(process.env.EATLAND_CHROMIUM ?? 'chromium', [
    '--headless', '--disable-gpu', '--no-first-run', '--disable-background-networking',
    '--disable-dev-shm-usage', `--remote-debugging-address=${loopback}`,
    '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank',
  ], { stdio: ['ignore', 'ignore', 'pipe'] });
  let browserError;
  let stderr = '';
  browser.on('error', (error) => { browserError = error; });
  browser.stderr.setEncoding('utf8');
  browser.stderr.on('data', (data) => { stderr = (stderr + data).slice(-4096); });

  const portFile = join(profile, 'DevToolsActivePort');
  let endpoint;
  for (let attempt = 0; attempt < 100; attempt++) {
    if (browserError) throw browserError;
    if (browser.exitCode !== null || browser.signalCode !== null) break;
    try {
      const [port, path] = (await readFile(portFile, 'utf8')).trim().split('\n');
      if (/^[1-9]\d{0,4}$/.test(port) && /^\/devtools\/browser\/[a-f0-9-]+$/.test(path)) {
        endpoint = `ws://${loopback}:${port}${path}`;
        break;
      }
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
    await pause(200);
  }
  if (!endpoint) throw new Error(`Chromium did not expose a loopback debugger.\n${stderr}`);

  socket = new WebSocket(endpoint);
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Chromium debugger did not connect.')), 5000);
    socket.addEventListener('open', () => { clearTimeout(timer); resolve(); }, { once: true });
    socket.addEventListener('error', () => {
      clearTimeout(timer);
      reject(new Error('Chromium debugger connection failed.'));
    }, { once: true });
  });

  let errors = 0;
  const pending = new Map();
  let nextId = 0;
  socket.addEventListener('message', ({ data }) => {
    const message = JSON.parse(data);
    if (message.method === 'Runtime.exceptionThrown' ||
        (message.method === 'Runtime.consoleAPICalled' && message.params.type === 'error')) errors++;
    const waiter = pending.get(message.id);
    if (!waiter) return;
    clearTimeout(waiter.timer);
    pending.delete(message.id);
    if (message.error) waiter.reject(new Error(message.error.message));
    else waiter.resolve(message.result);
  });
  const failPending = () => {
    for (const waiter of pending.values()) {
      clearTimeout(waiter.timer);
      waiter.reject(new Error('Chromium terminated during smoke.'));
    }
    pending.clear();
  };
  browser.on('exit', failPending);
  socket.addEventListener('close', failPending);
  socket.addEventListener('error', failPending);

  function send(method, params = {}, sessionId) {
    return new Promise((resolve, reject) => {
      const id = ++nextId;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error(`Chromium command timed out: ${method}`));
      }, 5000);
      pending.set(id, { resolve, reject, timer });
      socket.send(JSON.stringify({ id, method, params, sessionId }));
    });
  }

  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const command = (method, params) => send(method, params, sessionId);
  await command('Runtime.enable');
  await command('Accessibility.enable');

  const url = `http://${loopback}:${server.address().port}/`;
  await command('Page.navigate', { url });
  for (const width of [390, 1280]) {
    await command('Emulation.setDeviceMetricsOverride', {
      width, height: 800, deviceScaleFactor: 1, mobile: false,
    });
    let text = [];
    for (let attempt = 0; attempt < 75; attempt++) {
      const tree = await command('Accessibility.getFullAXTree');
      const placeholder = tree.nodes.find((node) =>
        node.name?.value === 'Enable accessibility' && node.backendDOMNodeId);
      if (placeholder) {
        const { object } = await command('DOM.resolveNode', {
          backendNodeId: placeholder.backendDOMNodeId,
        });
        if (object.objectId) {
          await command('Runtime.callFunctionOn', {
            objectId: object.objectId,
            functionDeclaration: 'function () { this.click(); }',
          });
        }
      }
      text = tree.nodes.map((node) => node.name?.value);
      if (text.includes('Backend unavailable')) break;
      await pause(400);
    }
    assert.ok(text.includes('Backend unavailable'), `Missing unavailable state at ${width}px`);
    assert.ok(text.some((name) => typeof name === 'string' && name.startsWith('About')),
      `Missing navigation at ${width}px`);
    assert.equal(errors, 0, 'Uncaught exception or browser console error');
    console.log(`Web smoke passed at ${width}px`);
  }
} finally {
  if (socket?.readyState === WebSocket.OPEN) socket.close();
  if (browser && browser.exitCode === null && browser.signalCode === null && browser.pid) {
    browser.kill();
    await Promise.race([once(browser, 'exit'), pause(2000)]);
    if (browser.exitCode === null && browser.signalCode === null) browser.kill('SIGKILL');
  }
  server.close();
  await rm(profile, { recursive: true, force: true, maxRetries: 3 });
}
