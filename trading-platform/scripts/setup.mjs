import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
const root = fileURLToPath(new URL('..', import.meta.url));
const windows = process.platform === 'win32';
function run(command, args, cwd = root) {
  const result = spawnSync(command, args, { cwd, stdio: 'inherit', shell: windows && command === 'npm' });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}
run(windows ? 'py' : 'python3', windows ? ['-3.12', '-m', 'venv', 'backend/.venv'] : ['-m', 'venv', 'backend/.venv']);
const python = resolve(root, windows ? 'backend/.venv/Scripts/python.exe' : 'backend/.venv/bin/python');
run(python, ['-m', 'pip', 'install', '-r', 'requirements.lock.txt'], resolve(root, 'backend'));
run('npm', ['ci']);
run('npm', ['ci'], resolve(root, 'frontend'));
run('npm', ['run', 'build'], resolve(root, 'frontend'));
console.log('Setup complete. Run npm run dev from trading-platform.');
