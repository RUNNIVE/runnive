# Ornel for Claude Desktop

This bundle starts the MCP bridge in an already installed Windows copy of Ornel. The Ornel app
stores the per-connection token and permissions; no secret is embedded in this package.

Build output includes the current `.mcpb` extension and a byte-identical legacy `.dxt` alias.
Ornel must be installed from the Microsoft Store (found through its `Ornel.exe` execution alias), in a standard location, or available as `Ornel.exe` on `PATH`. An explicit
path can be supplied through `ORNEL_EXECUTABLE`.
