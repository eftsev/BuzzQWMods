# PKG Option for Build Pack (RPCS3/PS3)

## 1.0 (2026-12-16)
- "Save PKG (RPCS3/PS3)" in Build pack. Replaces the Question Pack PKG Exporter mod (0.1.1, removed): the
  same PKG format, now built by Studio itself in C++ (src/ps3_pkg_export.*), one PKG per built pack.
- Import opens these PKGs while the mod is on (moved from the exporter mod).
