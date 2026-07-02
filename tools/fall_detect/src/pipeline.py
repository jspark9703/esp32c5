"""
Real-time fall detection pipeline orchestration.

Scheduled asyncio task that ticks every stride_sec, pulling CSI windows from
the monitor and running the detection pipeline.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Optional

from .streaming_features import compute_final_signal, FinalSignalResult
from .fall_state_machine import FallDetector, FallState


@dataclass
class PipelineConfig:
    """All configurable parameters for the detection pipeline."""
    window_sec: float = 3.0
    stride_sec: float = 0.5
    fs_hz: float = 100.0
    mv_window_sec: float = 0.5
    n_streams: int = 10
    bandpass_low: float = 2.0
    bandpass_high: float = 50.0
    bandpass_order: int = 4
    mv_threshold: float = 2.5
    min_duration_s: float = 0.5
    merge_gap_s: float = 0.25
    max_duration_s: float = 2.0
    cooldown_s: float = 3.0

    @property
    def omega(self) -> int:
        """Derive omega (moving-variance half-width) from mv_window_sec."""
        return max(1, round((self.mv_window_sec * self.fs_hz - 1) / 2))


@dataclass
class DetectionOutput:
    """Per-tick detection output."""
    state: str
    mv_current: float
    mv_threshold: float
    confidence: float
    cooldown_remaining_s: float
    last_fall_at: Optional[str]
    just_triggered: bool
    selected_indices: list[int]
    q_values: list[float]
    raw_samples: int
    resampled_samples: int
    interp_steps: int
    fallback_steps: int
    irregular_gaps: int
    nonpositive_gaps: int
    actual_pps: float
    window_duration_s: float
    final_signal: list[float]
    pipeline_latency_ms: float
    updated_at: str


class DetectionPipeline:
    """Detection pipeline instance operating on the single EspMonitor's CSI buffer."""

    def __init__(self, cfg: PipelineConfig):
        self.cfg = cfg
        self.detector = FallDetector(
            mv_threshold=cfg.mv_threshold,
            min_duration_s=cfg.min_duration_s,
            merge_gap_s=cfg.merge_gap_s,
            max_duration_s=cfg.max_duration_s,
            cooldown_s=cfg.cooldown_s
        )

    def run_once(self, monitor) -> Optional[DetectionOutput]:
        """
        Run the detection pipeline once for this monitor.

        Args:
            monitor: EspMonitor instance.

        Returns:
            DetectionOutput on success, None if insufficient data.
        """
        t_start = time.time()

        # Get window from monitor's CSI buffer
        window = monitor.get_window(self.cfg.window_sec)
        if window is None or len(window[0]) < 30:
            return None

        timestamps_us, amp_2d = window

        # Run signal processing pipeline
        result = compute_final_signal(
            timestamps_us,
            amp_2d,
            window_sec=self.cfg.window_sec,
            stride_sec=self.cfg.stride_sec,
            fs_hz=self.cfg.fs_hz,
            omega=self.cfg.omega,
            n_streams=self.cfg.n_streams,
            bandpass_low=self.cfg.bandpass_low,
            bandpass_high=self.cfg.bandpass_high,
            bandpass_order=self.cfg.bandpass_order
        )
        if result is None:
            return None

        # Update state machine
        now_s = time.time()
        status = self.detector.update(now_s, result.mv_current)

        # Compute actual packet rate
        if result.window_duration_s > 0:
            actual_pps = result.window_sample_count / result.window_duration_s
        else:
            actual_pps = 0.0

        latency_ms = (time.time() - t_start) * 1000

        return DetectionOutput(
            state=status.state.value,
            mv_current=status.mv_current,
            mv_threshold=status.mv_threshold,
            confidence=min(status.confidence, 1.0),  # Cap at 1.0 for display
            cooldown_remaining_s=status.cooldown_remaining_s,
            last_fall_at=status.last_fall_at,
            just_triggered=status.just_triggered,
            selected_indices=result.selected_indices.tolist(),
            q_values=result.q_values.tolist(),
            raw_samples=result.resample_stats.get("raw_samples", 0),
            resampled_samples=result.resample_stats.get("resampled_samples", 0),
            interp_steps=result.resample_stats.get("interp_steps", 0),
            fallback_steps=result.resample_stats.get("fallback_steps", 0),
            irregular_gaps=result.resample_stats.get("irregular_gaps", 0),
            nonpositive_gaps=result.resample_stats.get("nonpositive_gaps", 0),
            actual_pps=actual_pps,
            window_duration_s=result.window_duration_s,
            final_signal=result.final_signal.tolist(),
            pipeline_latency_ms=latency_ms,
            updated_at=time.time()
        )

    def update_config(self, cfg: PipelineConfig):
        """Live config update (e.g., from /detection/config endpoint)."""
        self.cfg = cfg
        self.detector.mv_threshold = cfg.mv_threshold
        self.detector.min_duration_s = cfg.min_duration_s
        self.detector.merge_gap_s = cfg.merge_gap_s
        self.detector.max_duration_s = cfg.max_duration_s
        self.detector.cooldown_s = cfg.cooldown_s


async def detection_loop(
    monitor,
    cfg: PipelineConfig,
    executor,
    stop_event: asyncio.Event
):
    """
    Main detection pipeline loop.

    Runs as an asyncio task, ticking every cfg.stride_sec. Dispatches the
    single pipeline run to the executor (thread pool) so numpy/scipy work
    doesn't block the event loop.

    Args:
        monitor: EspMonitor instance (the single CSI source).
        cfg: PipelineConfig.
        executor: ThreadPoolExecutor for offloading numpy work.
        stop_event: asyncio.Event to signal shutdown.
    """
    loop = asyncio.get_event_loop()
    pipeline: DetectionPipeline | None = None
    was_running = False

    while not stop_event.is_set():
        try:
            await asyncio.sleep(cfg.stride_sec)

            if not monitor.running:
                if was_running:
                    pipeline = None
                was_running = False
                continue

            was_running = True
            if pipeline is None:
                pipeline = DetectionPipeline(cfg)
            else:
                pipeline.update_config(cfg)

            task = loop.run_in_executor(executor, pipeline.run_once, monitor)
            try:
                result = await asyncio.wait_for(task, timeout=cfg.stride_sec)
                if result:
                    monitor.set_detection_result(result)
            except asyncio.TimeoutError:
                pass
            except Exception:
                pass

        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(0.1)
