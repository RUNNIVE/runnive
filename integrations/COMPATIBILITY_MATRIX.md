# AI connection compatibility matrix

This matrix separates contracts that can run in CI from checks that require an installed desktop
client and real Windows input devices.

## Automated on every release

| Surface | Contract |
| --- | --- |
| MCP protocol | Initialize with `2025-06-18`; reject unsupported request shapes; compact successful tool results |
| MCP profiles | `execute` excludes authoring/recording; `author` includes authoring; `full` includes both |
| Authentication | Master and per-client tokens work independently; revoked/rotated tokens stop working |
| Permissions | Read, author, run, capture, record, usage, and recovery are checked per endpoint |
| Heartbeat | A connection is live only when its authenticated heartbeat is newer than 90 seconds |
| Codex plugin | Manifest validates, `.mcp.json` contains no token, launcher uses `ORNEL_CONNECTION_ID=codex` |
| Claude bundle | `manifest.json` and `server/index.js` exist; Windows-only compatibility is declared; no token is bundled |
| Legacy Claude | `.mcpb` and `.dxt` outputs are byte-identical |
| Workflow safety | Full-state round trip, fingerprint conflict, partial patch preservation, and atomic writes pass |
| Visual checkpoints | Narrow region survives `.ams` round trip and each active checkpoint delivers at most one image |
| Metrics/recovery | Token break-even math is fingerprint-scoped; failure signatures retrieve the matching recipe |

## Real-device release checks

| Environment | Required check |
| --- | --- |
| Windows 10 and 11 | Fresh install, app auto-start from MCP, connect/disconnect, token rotation, upgrade over prior version |
| Codex desktop | Install plugin, restart, receive heartbeat, list tools for all three profiles, run one workflow |
| Claude Desktop current | Install `ornel.mcpb`, receive heartbeat, approve/deny recording, return one checkpoint image |
| Claude Desktop legacy | Install `ornel.dxt` on the oldest supported client and run health check |
| DPI 100/125/150/200% | Record click, capture trigger, replay, and compare the physical target |
| Single/dual display | Include negative monitor coordinates, different scale factors, TV as second display, unplug/replug |
| Locked/UAC desktop | Confirm structured non-recoverable failure and no unintended input |
| Update/rollback | Preserve workflows, agent registry, permissions, metrics DB, assets, and recipes |

Release is blocked when an automated contract fails. A real-device failure is recorded with the
diagnostic ZIP, Windows build, scale, monitor rectangles, client version, Ornel version, workflow
fingerprint, run ID, and failure signature so it can be reproduced without the user's macro data.
