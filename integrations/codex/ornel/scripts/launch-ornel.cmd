@echo off
rem SPDX-FileCopyrightText: 2026 ORNel
rem SPDX-License-Identifier: GPL-3.0-only
rem Starts the Ornel MCP bridge for Codex.
rem
rem Why cmd and not PowerShell: a .ps1 file only runs with "-ExecutionPolicy Bypass",
rem an option antivirus and Store review treat as suspicious. cmd has no such policy.
rem
rem Never print to stdout here. Codex reads JSON-RPC from stdout; one stray line breaks it.
rem
rem Search order (keep in sync with integrations/claude/ornel-mcpb/server/index.js):
rem   1. ORNEL_EXECUTABLE           explicit path set by the user
rem   2. WindowsApps\Ornel.exe      Microsoft Store install (execution alias, same path every version)
rem   3. Ornel.exe on PATH
rem   4. LOCALAPPDATA\Programs\Ornel, LOCALAPPDATA\Ornel, ProgramFiles\Ornel
setlocal
set "ORNEL_EXE="
if defined ORNEL_EXECUTABLE if exist "%ORNEL_EXECUTABLE%" set "ORNEL_EXE=%ORNEL_EXECUTABLE%"
if not defined ORNEL_EXE if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\Microsoft\WindowsApps\Ornel.exe" set "ORNEL_EXE=%LOCALAPPDATA%\Microsoft\WindowsApps\Ornel.exe"
if not defined ORNEL_EXE for %%P in (Ornel.exe) do if not "%%~$PATH:P"=="" set "ORNEL_EXE=%%~$PATH:P"
if not defined ORNEL_EXE if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\Programs\Ornel\Ornel.exe" set "ORNEL_EXE=%LOCALAPPDATA%\Programs\Ornel\Ornel.exe"
if not defined ORNEL_EXE if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\Ornel\Ornel.exe" set "ORNEL_EXE=%LOCALAPPDATA%\Ornel\Ornel.exe"
if not defined ORNEL_EXE if defined ProgramFiles if exist "%ProgramFiles%\Ornel\Ornel.exe" set "ORNEL_EXE=%ProgramFiles%\Ornel\Ornel.exe"
if not defined ORNEL_EXE (
  >&2 echo Ornel.exe was not found. Install Ornel, then set up the AI connection again.
  exit /b 2
)
"%ORNEL_EXE%" --agent-mcp
exit /b %ERRORLEVEL%
