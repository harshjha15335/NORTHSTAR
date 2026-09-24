import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
const root = fileURLToPath(new URL('..', import.meta.url));
const windows = process.platform === 'win32';
const python = resolve(root, windows ? 'backend/.venv/Scripts/python.exe' : 'backend/.venv/bin/python');
for (const [command, args, cwd] of [
  [python, ['-m', 'pytest', '-q'], resolve(root, 'backend')],
  ['npm', ['run', 'build'], resolve(root, 'frontend')],
]) {
  const result = spawnSync(command, args, { cwd, stdio: 'inherit', shell: windows && command === 'npm' });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}
