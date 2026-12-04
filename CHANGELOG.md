# Changelog
<!-- harvestwright: alla-windows-use https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/windows_use_autonomous_agent tier A 2026-12-03 -->

## 0.4.0 (2026-12-03)

- New `elements <title-regex> [--json]` (Windows): lists a window's interactive, enabled, on-screen controls with a non-empty box (type, name, box, centre) in the same physical pixels `click` uses, through PowerShell's built-in UI Automation; no new dependency. Other OSes exit 2. Apps with no UI Automation provider (Tk, canvas apps, games, and WinForms/Win32 controls as seen by the .NET client, which reports them as Pane) list nothing: use `shot` there.
- Tests: unit tests of the filter and the coordinate rescale on fake nodes; a live test against a new WPF target (`tests/target_wpf.ps1`) checks five named controls are found with centre error under 3 px, the disabled one is left out, and a click at a listed centre lands.
- Credit: the filter rules (interactive control types, enabled, not offscreen, non-empty box, click the centre) follow the Windows-Use agent in awesome-llm-apps (Apache-2.0), https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/windows_use_autonomous_agent. Written fresh; no code copied.

Earlier versions: see `ai-docs/log/ARCHIVE.md`.
