# YOLO EYE/Spiral integration discovery — 2026-12-24

This is a read-only source audit; no firmware flash, hardware run, training admission, or independent integration test has occurred.

| Existing source (current default branch) | Verified interface/role | Integration decision |
|---|---|---|
| Hawkar-usls/janus-distributed-ai-swarm `firmware/blind_eye/BLIND_EYE.ino` | M5Unified, WiFi, ArduinoJson, STHS34PF80, LittleFS, ESP-NOW; 8-sector Kenshi bus; embedded Tachyon temporal memory and Physarious-inspired gates. Firmware explicitly says AtomS3R has no camera. | Reuse existing event/prophecy outputs, not YOLO bounding-box model or duplicate firmware. |
| Same repo `docs/blind-eye-calibration.md` | Current presence must be separated from predicted presence; calibrate sensor thresholds and anti-ghost on hardware. | Fail closed on stale prediction; require hardware logs before claims of detection. |
| Hawkar-usls/Janus_Genesis `play_genesis_spiral.py` | Canonical ORIGIN -> EXPERIENCE -> RETURN -> ORIGIN_PRIME adapter; read-only request state adds `_janus_spiral`; explicitly does not create execution authority. | Preserve existing adapter; do not reimplement or write through read-only state. |
| Hawkar-usls/Janus-Demiurge `experiments/ocean_transformer/zeno_temporal_001.py` | Mathematical Markov transition for two-level quantum Zeno baseline. | NOT a substitute for EYE's sector Markov model; avoid false interface equivalence. |

Evidence anchors:
- https://github.com/Hawkar-usls/janus-distributed-ai-swarm/blob/main/firmware/blind_eye/BLIND_EYE.ino
- https://github.com/Hawkar-usls/janus-distributed-ai-swarm/blob/main/docs/blind-eye-calibration.md
- https://github.com/Hawkar-usls/Janus_Genesis/blob/main/play_genesis_spiral.py
- https://github.com/Hawkar-usls/Janus-Demiurge/blob/main/experiments/ocean_transformer/zeno_temporal_001.py

## Missing evidence and HOLD conditions

1. Firmware protocol packet schema, sequence and provenance need exact extraction and test fixtures; no live M5Stack access is established.
2. Locate the canonical 5D D1-D5 source bytes in Meta Registry; the Genesis semantic spiral is not by itself proof of the 5D protocol.
3. No current code-level Dijkstra consumer was found in the initial indexed search. Do not invent one.
4. Identify existing Physarious runtime and compare to firmware's explicit micro-brother before reuse.
5. No cross-repository contract tests, Actions runs, hardware logs, or independent MAAT evidence yet.
6. YOLO's IoU/NMS math is for image boxes; TMOS camera-absent firmware cannot emit camera bounding boxes without an additional supported sensor and independent evidence.

Next safe implementation: versioned read-only EYE telemetry schema adapter, exact fixture replay from genuine archived telemetry, and independent cross-repo contract tests. Until then: INTEGRATION_HOLD.
