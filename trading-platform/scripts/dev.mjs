import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
const root = fileURLToPath(new URL('..', import.meta.url));
const windows = process.platform === 'win32';
const python = resolve(root, windows ? 'backend/.venv/Scripts/python.exe' : 'backend/.venv/bin/python');
const children = [
  spawn(python, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8010'], { cwd: resolve(root, 'backend'), stdio: 'inherit' }),
  spawn('npm', ['run', 'dev', '--', '--host', '127.0.0.1', '--port', '5174'], { cwd: resolve(root, 'frontend'), stdio: 'inherit', shell: windows }),
];
let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const child of children) {
    if (!child.pid) continue;
    if (windows) spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
    else child.kill('SIGTERM');
  }
  process.exitCode = code;
}
for (const child of children) {
  child.on('error', error => { console.error(error.message); stop(1); });
  child.on('exit', code => stop(code ?? 1));
}
process.on('SIGINT', () => stop());
process.on('SIGTERM', () => stop());
console.log('Dashboard: http://127.0.0.1:5174 | API docs: http://127.0.0.1:8010/docs');
