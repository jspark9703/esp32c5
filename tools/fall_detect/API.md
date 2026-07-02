# Fall Detection MVP — API Reference

Complete REST API and WebSocket endpoint documentation for the real-time fall detection system.

## Base URL

```
http://localhost:8000
```

## Authentication

No authentication required (local development MVP).

---

## Health & Index

### `GET /`
Serves the browser dashboard (static/index.html).

**Response**: HTML page

---

### `GET /health`
Health check endpoint.

**Response**:
```json
{
  "status": "ok"
}
```

---

## Monitor Control

### `POST /monitor/start`
Start monitoring CSI from an ESP32 receiver device.

**Request Body**:
```json
{
  "port": "COM3"
}
```

**Parameters**:
- `port` (string, required): Serial port name (e.g., `COM3`, `/dev/ttyUSB0`)

**Response**:
```json
{
  "running": true,
  "port": "COM3",
  "packet_count": 0,
  "error": null
}
```

**Status Codes**:
- `200`: Monitoring started successfully
- `400`: Invalid request

---

### `POST /monitor/stop`
Stop monitoring CSI.

**Request Body**: (empty)

**Response**:
```json
{
  "running": false,
  "port": null,
  "packet_count": 0,
  "error": null
}
```

---

### `GET /monitor/status`
Get current monitor status and packet count.

**Response**:
```json
{
  "running": true,
  "port": "COM3",
  "packet_count": 1250,
  "error": null
}
```

---

### `GET /monitor/snapshot`
Get latest CSI snapshot (packet count, CSI amplitudes, and detection results).

**Response**:
```json
{
  "running": true,
  "packet_count": 1250,
  "csi_amplitudes": [12.5, 14.3, 11.2, ..., 13.8],
  "detection": {
    "state": "idle",
    "mv_current": 0.8,
    "mv_threshold": 1.0,
    "confidence": 0.8,
    "cooldown_remaining_s": 0.0,
    "last_fall_at": null,
    "just_triggered": false,
    "selection": { ... },
    "quality": { ... },
    "final_signal": [...],
    "pipeline_latency_ms": 12.5,
    "updated_at": 1688395335.1234567
  }
}
```

---

## Detection Configuration

### `GET /detection/config`
Retrieve the current detection pipeline configuration.

**Response**:
```json
{
  "window_sec": 3.0,
  "stride_sec": 0.5,
  "fs_hz": 100.0,
  "mv_window_sec": 0.5,
  "n_streams": 10,
  "bandpass_low": 2.0,
  "bandpass_high": 50.0,
  "bandpass_order": 4,
  "mv_threshold": 1.0,
  "min_duration_s": 0.5,
  "merge_gap_s": 0.25,
  "max_duration_s": 2.0,
  "cooldown_s": 3.0
}
```

---

### `POST /detection/config`
Update detection pipeline configuration (partial update).

**Request Body** (all fields optional):
```json
{
  "mv_threshold": 0.8,
  "min_duration_s": 0.4,
  "cooldown_s": 2.5
}
```

**Parameters**:
- `window_sec`: CSI sliding window duration (seconds)
- `stride_sec`: Pipeline update interval (seconds)
- `fs_hz`: Target resampling frequency (Hz)
- `mv_window_sec`: Moving-variance window duration (seconds)
- `n_streams`: Number of top subcarriers to select
- `bandpass_low`: Bandpass lower cutoff (Hz)
- `bandpass_high`: Bandpass upper cutoff (Hz)
- `bandpass_order`: Butterworth filter order
- `mv_threshold`: Moving-variance threshold for fall trigger
- `min_duration_s`: Minimum time above threshold to confirm fall (seconds)
- `merge_gap_s`: Max gap to merge consecutive detections (seconds)
- `max_duration_s`: Hard cap on fall duration (seconds)
- `cooldown_s`: Lockout duration after fall (seconds)

**Response**:
```json
{
  "status": "ok",
  "config": { ... }
}
```

**Status Codes**:
- `200`: Config updated successfully
- `400`: Invalid parameter values

---

## WebSocket

### `WS /ws/live`
Real-time streaming of monitor status, CSI data, and detection results.

**Connection**:
```javascript
const ws = new WebSocket('ws://localhost:8000/ws/live');
ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log(data);
};
```

**Update Frequency**: ~10 Hz (every 100ms)

**Message Format**:
```json
{
  "running": true,
  "packet_count": 1250,
  "csi_amplitudes": [12.5, 14.3, ..., 13.8],
  "detection": {
    "state": "fall",
    "mv_current": 1.45,
    "mv_threshold": 1.0,
    "confidence": 1.45,
    "cooldown_remaining_s": 0.0,
    "last_fall_at": "2026-07-03T14:22:15.123000",
    "just_triggered": false,
    "selection": {
      "indices": [5, 8, 12, 15, 18, 21, 24, 27, 29, 1],
      "q_values": [2.34, 2.15, 1.98, 1.87, 1.76, 1.65, 1.54, 1.43, 1.32, 1.21]
    },
    "quality": {
      "interp_steps": 5,
      "fallback_steps": 0,
      "irregular_gaps": 0,
      "nonpositive_gaps": 0,
      "actual_pps": 100.5,
      "window_duration_s": 3.02
    },
    "final_signal": [-0.12, 0.34, 0.56, ..., -0.21],
    "pipeline_latency_ms": 12.5,
    "updated_at": 1688395335.1234567
  }
}
```

**DetectionInfo Fields**:

| Field | Type | Description |
|-------|------|-------------|
| `state` | string | Current fall state: `idle`, `suspect`, `fall`, `cooldown` |
| `mv_current` | float | Current moving-variance value |
| `mv_threshold` | float | Configured threshold for fall trigger |
| `confidence` | float | Ratio of current MV to threshold (1.0 = at threshold) |
| `cooldown_remaining_s` | float | Seconds remaining in cooldown state |
| `last_fall_at` | string | ISO timestamp of last detected fall (or null) |
| `just_triggered` | bool | `true` if state just transitioned to FALL this tick |
| `selection.indices` | array | Indices of selected subcarriers |
| `selection.q_values` | array | Q-values (activity sensitivity) of selected subcarriers |
| `quality.interp_steps` | int | Number of interpolated samples during resampling |
| `quality.fallback_steps` | int | Number of samples copied (irregular gaps or short windows) |
| `quality.irregular_gaps` | int | Count of timestamp gaps that exceeded tolerance |
| `quality.nonpositive_gaps` | int | Count of non-increasing timestamps (clock anomalies) |
| `quality.actual_pps` | float | Measured packet rate (packets per second) |
| `quality.window_duration_s` | float | Actual duration of the 3-second window processed |
| `final_signal` | array | Normalized combined signal (z-scored) |
| `pipeline_latency_ms` | float | Processing latency for this tick (milliseconds) |
| `updated_at` | float | Timestamp when this result was computed (seconds since epoch) |

---

## Data Models

### StatusResponse
```json
{
  "running": boolean,
  "port": "string | null",
  "packet_count": integer,
  "error": "string | null"
}
```

### SnapshotResponse
```json
{
  "running": boolean,
  "packet_count": integer,
  "csi_amplitudes": [number],
  "detection": "DetectionInfo | null"
}
```

### DetectionInfo
```json
{
  "state": "idle | suspect | fall | cooldown",
  "mv_current": number,
  "mv_threshold": number,
  "confidence": number,
  "cooldown_remaining_s": number,
  "last_fall_at": "string | null",
  "just_triggered": boolean,
  "selection": { "indices": [integer], "q_values": [number] },
  "quality": {
    "interp_steps": integer,
    "fallback_steps": integer,
    "irregular_gaps": integer,
    "nonpositive_gaps": integer,
    "actual_pps": number,
    "window_duration_s": number
  },
  "final_signal": [number],
  "pipeline_latency_ms": number,
  "updated_at": number
}
```

### DetectionConfigUpdate (request body for POST /detection/config)
```json
{
  "window_sec": number | null,
  "stride_sec": number | null,
  "fs_hz": number | null,
  "mv_window_sec": number | null,
  "n_streams": integer | null,
  "bandpass_low": number | null,
  "bandpass_high": number | null,
  "bandpass_order": integer | null,
  "mv_threshold": number | null,
  "min_duration_s": number | null,
  "merge_gap_s": number | null,
  "max_duration_s": number | null,
  "cooldown_s": number | null
}
```

---

## Error Responses

### 400 Bad Request
```json
{
  "detail": "At least one ESP port must be provided"
}
```

### 404 Not Found
```json
{
  "detail": "Session not found"
}
```

### 500 Internal Server Error
```json
{
  "detail": "Internal server error message"
}
```

---

## Example Workflows

### Calibrate Threshold

1. Start monitoring:
   ```bash
   curl -X POST http://localhost:8000/monitor/start \
     -H "Content-Type: application/json" \
     -d '{"port": "COM3"}'
   ```

2. Open dashboard and shake device, observe `mv_current` value

3. Update threshold to ~50-70% of observed peak:
   ```bash
   curl -X POST http://localhost:8000/detection/config \
     -H "Content-Type: application/json" \
     -d '{"mv_threshold": 1.2}'
   ```

4. Test again and refine as needed

### Monitor Live Detection

1. Get live updates via WebSocket (automatic in browser dashboard)

2. Or poll via REST:
   ```bash
   while true; do
     curl http://localhost:8000/monitor/snapshot | jq '.detection.state'
     sleep 1
   done
   ```

---

## Performance Notes

- **Pipeline latency**: Typically 8-15ms per 3-second window (measured in `DetectionInfo.pipeline_latency_ms`)
- **WebSocket update rate**: 10 Hz (every 100ms)
- **Detection update rate**: 2 Hz (every 0.5s stride_sec)
- **CSI buffer**: Holds ~15 seconds of data at 100pps (1500 packets)
- **Memory**: ~500 MB for CSI buffer + pipeline state

---

## Live Configuration Best Practices

- **Adjust only one parameter at a time** to understand the effect
- **Lower `mv_threshold`** for more sensitive detection (more false positives)
- **Increase `min_duration_s`** for more stable detection (fewer transients)
- **Reduce `cooldown_s`** for faster re-triggering (useful for multiple-fall scenarios)
- **Monitor `quality` fields** to detect packet loss or clock issues
