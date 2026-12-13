// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const { accessSync, constants } = require('fs');
const { join } = require('path');
const { spawn, spawnSync } = require('child_process');

function existing(path) {
  if (!path) return null;
  try {
    accessSync(path, constants.X_OK);
    return path;
  } catch (_) {
    return null;
  }
}

// Search order (keep in sync with integrations/codex/ornel/scripts/launch-ornel.cmd):
// explicit ORNEL_EXECUTABLE, Microsoft Store execution alias (same path for every version),
// Ornel.exe on PATH, then the usual install folders.
function findOrnel() {
  const candidates = [process.env.ORNEL_EXECUTABLE];
  if (process.env.LOCALAPPDATA) {
    candidates.push(join(process.env.LOCALAPPDATA, 'Microsoft', 'WindowsApps', 'Ornel.exe'));
  }
  for (const candidate of candidates) {
    const found = existing(candidate);
    if (found) return found;
  }
  const lookup = spawnSync('where.exe', ['Ornel.exe'], { encoding: 'utf8', windowsHide: true });
  if (lookup.status === 0) {
    const first = String(lookup.stdout || '').split(/\r?\n/).find(Boolean);
    if (existing(first)) return first;
  }
  candidates.length = 0;
  if (process.env.LOCALAPPDATA) {
    candidates.push(join(process.env.LOCALAPPDATA, 'Programs', 'Ornel', 'Ornel.exe'));
    candidates.push(join(process.env.LOCALAPPDATA, 'Ornel', 'Ornel.exe'));
  }
  if (process.env.ProgramFiles) candidates.push(join(process.env.ProgramFiles, 'Ornel', 'Ornel.exe'));
  for (const candidate of candidates) {
    const found = existing(candidate);
    if (found) return found;
  }
  return null;
}

const executable = findOrnel();
if (!executable) {
  process.stderr.write('Ornel.exe를 찾지 못했습니다. RUNNIVE를 설치하고 AI 연결을 다시 설정하세요.\n');
  process.exit(2);
}

const child = spawn(executable, ['--agent-mcp'], {
  stdio: 'inherit',
  windowsHide: true,
  env: {
    ...process.env,
    ORNEL_CONNECTION_ID: process.env.ORNEL_CONNECTION_ID || 'claude',
    ORNEL_MCP_PROFILE: process.env.ORNEL_MCP_PROFILE || 'auto',   // ⚙️ AI 연결의 도구 범위(기본 핵심, 4차 점검 E1)
  },
});
child.on('error', error => {
  process.stderr.write(`RUNNIVE MCP를 시작하지 못했습니다: ${error.message}\n`);
  process.exit(2);
});
child.on('exit', code => process.exit(Number.isInteger(code) ? code : 1));
