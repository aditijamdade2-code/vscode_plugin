"""
Edge Drift Monitor & Production Telemetry Hub (Phase 15)
Lyra AI Platform - Visual Edge Inference & Active Learning Studio

Capabilities:
1. Data Distribution & Confidence Drift: Computes Population Stability Index (PSI)
   over rolling confidence histograms (baseline vs current window) to alert on model degradation.
2. Out-of-Distribution (OOD) Frame Inspector: Analyzes sensor inputs for severe environmental
   corruptions (lens blur via Laplacian variance, extreme darkness, glare/whiteout, and low contrast).
3. Production Latency Profiling: Calculates p50, p90, and p99 latency percentiles over active windows.
4. Class Proportion Divergence: Tracks shifting class distributions over time to catch emerging real-world imbalances.
5. Interactive Drift Simulation: Synthesizes sensor drift and OOD spikes for live alert testing.
"""

import os
import sys
import time
import math
import json
import base64
import logging
from typing import Dict, List, Any, Optional, Tuple

import cv2
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("drift_monitor_engine")

_backend_dir = os.path.dirname(os.path.abspath(__file__))
DRIFT_REPORTS_DIR = os.path.join(_backend_dir, "drift_reports")
os.makedirs(DRIFT_REPORTS_DIR, exist_ok=True)


class DriftMonitorEngine:
    """
    In-memory continuous telemetry accumulator and distribution shift analyzer.
    """
    def __init__(self, max_buffer_size: int = 250):
        self.max_buffer_size = max_buffer_size
        self.baseline_events: List[Dict[str, Any]] = []
        self.current_events: List[Dict[str, Any]] = []
        self.ood_events: List[Dict[str, Any]] = []
        self._init_default_baseline()

    def _init_default_baseline(self):
        """Initializes a calibrated standard baseline distribution for confidence and latency."""
        np.random.seed(42)
        # 60 calibrated baseline events with high confidence typical of well-trained models
        for _ in range(60):
            # Beta distribution peaked around 0.75 - 0.85
            sim_conf = float(np.clip(np.random.beta(7, 2), 0.25, 0.98))
            sim_lat = float(np.random.normal(32.0, 5.0))
            cls_name = np.random.choice(["person", "car", "chair", "bottle"], p=[0.4, 0.3, 0.2, 0.1])
            self.baseline_events.append({
                "timestamp": time.time() - 3600 + len(self.baseline_events) * 20,
                "confidence": round(sim_conf, 3),
                "latency_ms": max(12.0, round(sim_lat, 1)),
                "class_name": cls_name,
                "blur_var": float(np.random.normal(240.0, 40.0)),
                "brightness": float(np.random.normal(128.0, 25.0)),
                "is_ood": False
            })

    def record_inference_event(
        self,
        confidences: List[float],
        latency_ms: float,
        class_names: List[str],
        img_bgr: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """Records a real or webcam inference event into the rolling window."""
        mean_conf = float(np.mean(confidences)) if confidences else 0.50
        lead_class = class_names[0] if class_names else "unclassified"

        ood_info = self.inspect_frame_ood(img_bgr) if img_bgr is not None else {
            "is_ood": False,
            "blur_var": 200.0,
            "brightness": 125.0,
            "contrast_std": 45.0,
            "anomalies": []
        }

        event = {
            "timestamp": time.time(),
            "confidence": round(mean_conf, 3),
            "latency_ms": round(latency_ms, 1),
            "class_name": lead_class,
            "blur_var": round(ood_info["blur_var"], 1),
            "brightness": round(ood_info["brightness"], 1),
            "is_ood": ood_info["is_ood"]
        }

        self.current_events.append(event)
        if len(self.current_events) > self.max_buffer_size:
            self.current_events.pop(0)

        if ood_info["is_ood"]:
            self.ood_events.append({
                "timestamp": event["timestamp"],
                "reason": ", ".join(ood_info["anomalies"]),
                "blur_var": event["blur_var"],
                "brightness": event["brightness"]
            })
            if len(self.ood_events) > 50:
                self.ood_events.pop(0)

        return event

    def inspect_frame_ood(self, img_bgr_or_path: Any) -> Dict[str, Any]:
        """
        Inspects input frame for severe camera/sensor corruption:
        - Severe Blur: Laplacian variance < 60
        - Extreme Darkness: Mean intensity < 35
        - Extreme Glare / Whiteout: Mean intensity > 225
        - Low Contrast: Grayscale std dev < 20
        """
        if isinstance(img_bgr_or_path, str):
            if not os.path.exists(img_bgr_or_path):
                return {"is_ood": True, "blur_var": 0.0, "brightness": 0.0, "contrast_std": 0.0, "anomalies": ["file_not_found"]}
            img = cv2.imread(img_bgr_or_path)
        elif isinstance(img_bgr_or_path, np.ndarray):
            img = img_bgr_or_path
        else:
            return {"is_ood": True, "blur_var": 0.0, "brightness": 0.0, "contrast_std": 0.0, "anomalies": ["invalid_image"]}

        if img is None or img.size == 0:
            return {"is_ood": True, "blur_var": 0.0, "brightness": 0.0, "contrast_std": 0.0, "anomalies": ["empty_frame"]}

        if len(img.shape) == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        else:
            gray = img

        # 1. Blur via Laplacian variance
        blur_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        # 2. Brightness mean
        mean_brightness = float(np.mean(gray))
        # 3. Contrast std
        contrast_std = float(np.std(gray))

        anomalies = []
        if blur_var < 60.0:
            anomalies.append(f"Severe Blur (variance {blur_var:.1f} < 60)")
        if mean_brightness < 35.0:
            anomalies.append(f"Extreme Darkness (brightness {mean_brightness:.1f} < 35)")
        elif mean_brightness > 225.0:
            anomalies.append(f"Extreme Glare/Whiteout (brightness {mean_brightness:.1f} > 225)")
        if contrast_std < 20.0:
            anomalies.append(f"Flat Contrast / Obstructed Lens (contrast {contrast_std:.1f} < 20)")

        is_ood = len(anomalies) > 0
        ood_score = round(min(1.0, len(anomalies) * 0.45 + (1.0 - min(blur_var, 200.0) / 200.0) * 0.35), 3)

        return {
            "is_ood": is_ood,
            "ood_score": ood_score,
            "blur_var": round(blur_var, 1),
            "brightness": round(mean_brightness, 1),
            "contrast_std": round(contrast_std, 1),
            "anomalies": anomalies,
            "verdict": "Out-of-Distribution Corrupted Sensor" if is_ood else "Clean Camera Distribution"
        }

    def compute_psi(self, expected_scores: List[float], actual_scores: List[float], num_bins: int = 5) -> Tuple[float, List[Dict[str, Any]]]:
        """
        Computes Population Stability Index (PSI) between baseline and actual distributions.
        Bins: [0.0-0.2, 0.2-0.4, 0.4-0.6, 0.6-0.8, 0.8-1.0]
        """
        bins = np.linspace(0.0, 1.0, num_bins + 1)
        eps = 1e-4

        expected_hist, _ = np.histogram(expected_scores, bins=bins)
        actual_hist, _ = np.histogram(actual_scores, bins=bins)

        expected_pct = (expected_hist + eps) / (len(expected_scores) + eps * num_bins)
        actual_pct = (actual_hist + eps) / (len(actual_scores) + eps * num_bins)

        psi_value = float(np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct)))
        psi_value = max(0.0, round(psi_value, 4))

        breakdown = []
        for i in range(num_bins):
            b_label = f"{bins[i]:.1f}-{bins[i+1]:.1f}"
            breakdown.append({
                "bin": b_label,
                "baseline_pct": round(float(expected_pct[i]) * 100.0, 1),
                "current_pct": round(float(actual_pct[i]) * 100.0, 1)
            })

        return psi_value, breakdown

    def get_drift_metrics(self) -> Dict[str, Any]:
        """Calculates comprehensive drift, latency, and distribution metrics."""
        events_to_eval = self.current_events if len(self.current_events) >= 10 else self.baseline_events

        baseline_confs = [e["confidence"] for e in self.baseline_events]
        current_confs = [e["confidence"] for e in events_to_eval]

        # Calculate PSI
        psi_score, conf_breakdown = self.compute_psi(baseline_confs, current_confs)

        if psi_score < 0.10:
            drift_status = "NORMAL"
            drift_color = "#34D399"
            drift_msg = "Model predictions are well-aligned with baseline calibration (PSI < 0.10)."
        elif psi_score < 0.25:
            drift_status = "MODERATE DRIFT"
            drift_color = "#FBBF24"
            drift_msg = "Moderate shift detected in confidence distributions (0.10 <= PSI < 0.25). Monitor sensor."
        else:
            drift_status = "SIGNIFICANT DRIFT"
            drift_color = "#F87171"
            drift_msg = "Severe prediction degradation / shift detected (PSI >= 0.25). Re-annotation recommended."

        # Latency percentiles
        latencies = [e["latency_ms"] for e in events_to_eval]
        lat_p50 = round(float(np.percentile(latencies, 50)), 1)
        lat_p90 = round(float(np.percentile(latencies, 90)), 1)
        lat_p99 = round(float(np.percentile(latencies, 99)), 1)

        # Class distributions
        baseline_classes: Dict[str, int] = {}
        for e in self.baseline_events:
            baseline_classes[e["class_name"]] = baseline_classes.get(e["class_name"], 0) + 1

        current_classes: Dict[str, int] = {}
        for e in events_to_eval:
            current_classes[e["class_name"]] = current_classes.get(e["class_name"], 0) + 1

        all_class_names = sorted(list(set(list(baseline_classes.keys()) + list(current_classes.keys()))))
        class_proportions = []
        for cname in all_class_names:
            base_p = round((baseline_classes.get(cname, 0) / max(len(self.baseline_events), 1)) * 100.0, 1)
            curr_p = round((current_classes.get(cname, 0) / max(len(events_to_eval), 1)) * 100.0, 1)
            class_proportions.append({
                "class_name": cname,
                "baseline_pct": base_p,
                "current_pct": curr_p
            })

        # OOD rate
        ood_count = sum(1 for e in events_to_eval if e.get("is_ood"))
        ood_rate = round((ood_count / max(len(events_to_eval), 1)) * 100.0, 1)

        return {
            "status": "success",
            "drift_status": drift_status,
            "drift_color": drift_color,
            "drift_message": drift_msg,
            "psi_score": psi_score,
            "total_evaluated_events": len(events_to_eval),
            "baseline_events_count": len(self.baseline_events),
            "current_events_count": len(self.current_events),
            "confidence_breakdown": conf_breakdown,
            "mean_confidence": round(float(np.mean(current_confs)), 3),
            "latency": {
                "p50_ms": lat_p50,
                "p90_ms": lat_p90,
                "p99_ms": lat_p99
            },
            "class_proportions": class_proportions,
            "ood_count": ood_count,
            "ood_rate_pct": ood_rate,
            "recent_ood_alarms": self.ood_events[-10:]
        }

    def simulate_drift_scenario(self, scenario: str = "moderate_drift") -> Dict[str, Any]:
        """
        Synthesizes realistic drift events for demonstration:
        - 'moderate_drift': Lower confidence predictions (0.35-0.55)
        - 'severe_drift': Very low confidence (0.15-0.35)
        - 'ood_spike': High blur and extreme darkness frames
        """
        np.random.seed(int(time.time()) % 1000)
        self.current_events = []
        num_events = 45

        if scenario == "severe_drift":
            for _ in range(num_events):
                conf = float(np.clip(np.random.beta(2, 6), 0.10, 0.45))
                lat = float(np.random.normal(55.0, 12.0))
                cls_name = np.random.choice(["person", "chair", "unknown"], p=[0.2, 0.2, 0.6])
                self.record_inference_event(
                    confidences=[conf],
                    latency_ms=lat,
                    class_names=[cls_name]
                )
        elif scenario == "ood_spike":
            for i in range(num_events):
                conf = float(np.clip(np.random.beta(3, 4), 0.20, 0.65))
                lat = float(np.random.normal(40.0, 8.0))
                is_corrupted = (i % 3 == 0)
                # Create a synthetic corrupted frame
                mock_frame = np.full((120, 120, 3), 15 if is_corrupted else 120, dtype=np.uint8)
                if is_corrupted:
                    # Very dark and flat
                    pass
                else:
                    cv2.rectangle(mock_frame, (20, 20), (100, 100), (255, 255, 255), -1)

                self.record_inference_event(
                    confidences=[conf],
                    latency_ms=lat,
                    class_names=["person" if not is_corrupted else "sensor_glitch"],
                    img_bgr=mock_frame
                )
        else: # moderate_drift
            for _ in range(num_events):
                conf = float(np.clip(np.random.beta(4, 4), 0.30, 0.60))
                lat = float(np.random.normal(38.0, 6.0))
                cls_name = np.random.choice(["person", "car", "bottle"], p=[0.5, 0.3, 0.2])
                self.record_inference_event(
                    confidences=[conf],
                    latency_ms=lat,
                    class_names=[cls_name]
                )

        return self.get_drift_metrics()

    def reset_buffers(self):
        """Clears current events to reset drift monitor."""
        self.current_events = []
        self.ood_events = []
        return {"status": "success", "message": "Telemetry buffers reset"}


# Global singleton instance
_drift_monitor_instance: Optional[DriftMonitorEngine] = None


def get_drift_monitor() -> DriftMonitorEngine:
    global _drift_monitor_instance
    if _drift_monitor_instance is None:
        _drift_monitor_instance = DriftMonitorEngine()
    return _drift_monitor_instance
