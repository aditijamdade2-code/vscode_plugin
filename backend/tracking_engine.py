"""
=============================================================================
Lyra AI Platform - Multi-Object Tracking & Spatial Trajectory Analytics Suite
Implements ByteTrack association for persistent Object IDs, motion vectors,
trajectory tail rendering, and bidirectional virtual tripwire line crossing.
=============================================================================
"""

import os
import sys
import time
import math
from typing import Dict, Any, List, Optional, Tuple, Set

try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False


def compute_iou(box1: List[float], box2: List[float]) -> float:
    """Compute Intersection over Union between two boxes [x1, y1, x2, y2]."""
    xA = max(box1[0], box2[0])
    yA = max(box1[1], box2[1])
    xB = min(box1[2], box2[2])
    yB = min(box1[3], box2[3])

    inter_w = max(0.0, xB - xA)
    inter_h = max(0.0, yB - yA)
    inter_area = inter_w * inter_h

    area1 = max(0.0, box1[2] - box1[0]) * max(0.0, box1[3] - box1[1])
    area2 = max(0.0, box2[2] - box2[0]) * max(0.0, box2[3] - box2[1])

    union = area1 + area2 - inter_area
    if union <= 0.0:
        return 0.0
    return inter_area / union


def line_segment_intersection(p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], p4: Tuple[float, float]) -> bool:
    """Check if segment (p1, p2) intersects with segment (p3, p4)."""
    def ccw(A, B, C):
        return (C[1] - A[1]) * (B[0] - A[0]) > (B[1] - A[1]) * (C[0] - A[0])

    return (ccw(p1, p3, p4) != ccw(p2, p3, p4)) and (ccw(p1, p2, p3) != ccw(p1, p2, p4))


def point_side_of_line(p: Tuple[float, float], l1: Tuple[float, float], l2: Tuple[float, float]) -> float:
    """Calculate signed side of point P relative to directed line L1 -> L2."""
    return (l2[0] - l1[0]) * (p[1] - l1[1]) - (l2[1] - l1[1]) * (p[0] - l1[0])


class TrackedObject:
    """Represents a single persistent object track across consecutive video frames."""

    def __init__(self, track_id: int, box: List[float], class_name: str, confidence: float, timestamp: float):
        self.track_id = track_id
        self.box = [float(c) for c in box]
        self.class_name = class_name
        self.confidence = float(confidence)
        self.first_seen = timestamp
        self.last_seen = timestamp
        self.hits = 1
        self.time_since_update = 0
        self.centroid = ((self.box[0] + self.box[2]) / 2.0, (self.box[1] + self.box[3]) / 2.0)
        self.history: List[Tuple[float, float]] = [self.centroid]
        self.crossed_tripwires: Set[str] = set()

    def update(self, box: List[float], confidence: float, timestamp: float):
        self.box = [float(c) for c in box]
        self.confidence = float(confidence)
        self.last_seen = timestamp
        self.hits += 1
        self.time_since_update = 0
        self.centroid = ((self.box[0] + self.box[2]) / 2.0, (self.box[1] + self.box[3]) / 2.0)
        self.history.append(self.centroid)
        if len(self.history) > 40:
            self.history.pop(0)

    def mark_missed(self):
        self.time_since_update += 1

    @property
    def dwell_seconds(self) -> float:
        return round(max(0.0, self.last_seen - self.first_seen), 1)

    @property
    def velocity_px_per_sec(self) -> float:
        if len(self.history) < 2 or (self.last_seen - self.first_seen) < 0.05:
            return 0.0
        p_prev = self.history[-2]
        p_curr = self.history[-1]
        dist = math.hypot(p_curr[0] - p_prev[0], p_curr[1] - p_prev[1])
        return round(dist * 15.0, 1)  # approx for 15fps camera stream


class LyraMultiObjectTracker:
    """Multi-object tracker with ByteTrack association and virtual tripwire crossing engine."""

    def __init__(self, max_age: int = 25, min_hits: int = 2, iou_thresh: float = 0.35):
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_thresh = iou_thresh
        self.next_id = 1
        self.tracks: List[TrackedObject] = []

        # Tripwire Configuration
        self.tripwire_enabled = True
        self.tripwire_id = "default_line"
        self.tripwire_label = "Entry / Exit Line"
        # Coordinates: normalized 0.0 - 1.0 (defaults to middle horizontal line)
        self.tripwire_norm = (0.05, 0.50, 0.95, 0.50)

        # Counters
        self.in_count = 0
        self.out_count = 0
        self.total_lifetime_tracks = 0

    def set_tripwire(self, x1: float, y1: float, x2: float, y2: float, label: str = "Virtual Tripwire", enabled: bool = True):
        """Set normalized coordinates for virtual line crossing tripwire."""
        self.tripwire_norm = (float(x1), float(y1), float(x2), float(y2))
        self.tripwire_label = label
        self.tripwire_enabled = bool(enabled)

    def reset_stats(self):
        """Reset counting stats and track history."""
        self.in_count = 0
        self.out_count = 0
        self.tracks.clear()
        self.next_id = 1

    def update(self, detections: List[Dict[str, Any]], frame_shape: Optional[Tuple[int, int]] = None) -> List[TrackedObject]:
        """
        Process detections for current frame, associate tracks, and evaluate line crossing.
        detections format: list of dicts with 'box' [x1, y1, x2, y2], 'confidence', 'class_name'.
        """
        now = time.time()
        frame_h, frame_w = frame_shape if frame_shape else (480, 640)

        # Parse detections
        high_dets = []
        low_dets = []
        for d in detections:
            box = d.get("box") or d.get("xyxy")
            if not box or len(box) < 4:
                continue
            conf = float(d.get("confidence") or d.get("conf") or 0.35)
            cname = str(d.get("class_name") or d.get("label") or "object")
            entry = {"box": [float(b) for b in box], "confidence": conf, "class_name": cname}

            if conf >= 0.45:
                high_dets.append(entry)
            elif conf >= 0.15:
                low_dets.append(entry)

        # First stage: Match active tracks with high-confidence detections
        unmatched_tracks = []
        matched_track_ids = set()
        unmatched_high_dets = list(range(len(high_dets)))

        for track in self.tracks:
            best_iou = 0.0
            best_d_idx = -1
            for d_idx in unmatched_high_dets:
                iou = compute_iou(track.box, high_dets[d_idx]["box"])
                if iou > best_iou:
                    best_iou = iou
                    best_d_idx = d_idx

            if best_iou >= self.iou_thresh and best_d_idx != -1:
                det = high_dets[best_d_idx]
                track.update(det["box"], det["confidence"], now)
                matched_track_ids.add(track.track_id)
                unmatched_high_dets.remove(best_d_idx)
            else:
                unmatched_tracks.append(track)

        # Second stage: Match remaining unmatched tracks with lower-confidence detections
        unmatched_low_dets = list(range(len(low_dets)))
        remaining_unmatched_tracks = []

        for track in unmatched_tracks:
            best_iou = 0.0
            best_d_idx = -1
            for d_idx in unmatched_low_dets:
                iou = compute_iou(track.box, low_dets[d_idx]["box"])
                if iou > best_iou:
                    best_iou = iou
                    best_d_idx = d_idx

            if best_iou >= (self.iou_thresh * 0.75) and best_d_idx != -1:
                det = low_dets[best_d_idx]
                track.update(det["box"], det["confidence"], now)
                matched_track_ids.add(track.track_id)
                unmatched_low_dets.remove(best_d_idx)
            else:
                remaining_unmatched_tracks.append(track)

        # Centroid distance fallback for fast motions or high latency webcam frames
        final_unmatched_tracks = []
        for track in remaining_unmatched_tracks:
            best_dist = 120.0  # max pixel displacement threshold
            best_high_idx = -1
            tc_x, tc_y = track.centroid
            for d_idx in unmatched_high_dets:
                det = high_dets[d_idx]
                if det["class_name"] != track.class_name:
                    continue
                db = det["box"]
                dc_x, dc_y = (db[0] + db[2]) / 2.0, (db[1] + db[3]) / 2.0
                dist = math.hypot(dc_x - tc_x, dc_y - tc_y)
                if dist < best_dist:
                    best_dist = dist
                    best_high_idx = d_idx

            if best_high_idx != -1:
                det = high_dets[best_high_idx]
                track.update(det["box"], det["confidence"], now)
                matched_track_ids.add(track.track_id)
                unmatched_high_dets.remove(best_high_idx)
            else:
                track.mark_missed()
                final_unmatched_tracks.append(track)

        # Initiate new tracks for unmatched high confidence detections
        for d_idx in unmatched_high_dets:
            det = high_dets[d_idx]
            new_track = TrackedObject(
                track_id=self.next_id,
                box=det["box"],
                class_name=det["class_name"],
                confidence=det["confidence"],
                timestamp=now
            )
            self.next_id += 1
            self.total_lifetime_tracks += 1
            self.tracks.append(new_track)

        # Filter out dead tracks
        self.tracks = [t for t in self.tracks if t.time_since_update <= self.max_age]

        # Evaluate Tripwire Line Crossing
        if self.tripwire_enabled and len(self.tracks) > 0:
            tx1 = self.tripwire_norm[0] * frame_w
            ty1 = self.tripwire_norm[1] * frame_h
            tx2 = self.tripwire_norm[2] * frame_w
            ty2 = self.tripwire_norm[3] * frame_h
            line_p1 = (tx1, ty1)
            line_p2 = (tx2, ty2)

            for track in self.tracks:
                if len(track.history) >= 2 and self.tripwire_id not in track.crossed_tripwires:
                    p_prev = track.history[-2]
                    p_curr = track.history[-1]

                    if line_segment_intersection(p_prev, p_curr, line_p1, line_p2):
                        side_prev = point_side_of_line(p_prev, line_p1, line_p2)
                        side_curr = point_side_of_line(p_curr, line_p1, line_p2)

                        if side_prev < 0 and side_curr >= 0:
                            self.in_count += 1
                            track.crossed_tripwires.add(self.tripwire_id)
                        elif side_prev > 0 and side_curr <= 0:
                            self.out_count += 1
                            track.crossed_tripwires.add(self.tripwire_id)

        return [t for t in self.tracks if t.hits >= self.min_hits or t.time_since_update == 0]

    def get_stats(self) -> Dict[str, Any]:
        """Return tracking statistics and tripwire crossing metrics."""
        return {
            "in_count": self.in_count,
            "out_count": self.out_count,
            "net_flow": self.in_count - self.out_count,
            "total_crossings": self.in_count + self.out_count,
            "active_tracks_count": len([t for t in self.tracks if t.time_since_update == 0]),
            "total_lifetime_tracks": self.total_lifetime_tracks,
            "tripwire_enabled": self.tripwire_enabled,
            "tripwire_coords": list(self.tripwire_norm),
            "tripwire_label": self.tripwire_label
        }

    def draw_overlays(self, frame, draw_trails: bool = True, draw_tripwire: bool = True):
        """Render persistent track IDs, bounding boxes, trajectory tails, and tripwire HUD on image."""
        if not _HAS_CV2 or frame is None:
            return frame

        h, w = frame.shape[:2]
        annotated = frame.copy()

        # Draw Tripwire Line if enabled
        if self.tripwire_enabled and draw_tripwire:
            tx1 = int(self.tripwire_norm[0] * w)
            ty1 = int(self.tripwire_norm[1] * h)
            tx2 = int(self.tripwire_norm[2] * w)
            ty2 = int(self.tripwire_norm[3] * h)

            # Glowing line effect
            cv2.line(annotated, (tx1, ty1), (tx2, ty2), (0, 165, 255), 4, cv2.LINE_AA)
            cv2.line(annotated, (tx1, ty1), (tx2, ty2), (255, 255, 255), 1, cv2.LINE_AA)
            cv2.circle(annotated, (tx1, ty1), 6, (0, 165, 255), -1)
            cv2.circle(annotated, (tx2, ty2), 6, (0, 165, 255), -1)

            # Label on line
            mid_x = int((tx1 + tx2) / 2)
            mid_y = int((ty1 + ty2) / 2) - 8
            cv2.putText(annotated, f"{self.tripwire_label} (In: {self.in_count} | Out: {self.out_count})",
                        (mid_x - 80, mid_y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)

        # Color palette for tracks
        colors = [
            (56, 189, 248),   # Sky blue
            (168, 85, 247),   # Purple
            (16, 185, 129),   # Emerald
            (245, 158, 11),   # Amber
            (239, 68, 68),    # Red
            (236, 72, 153)    # Pink
        ]

        active_tracks = [t for t in self.tracks if t.time_since_update == 0]

        for track in active_tracks:
            col = colors[track.track_id % len(colors)]
            x1, y1, x2, y2 = [int(v) for v in track.box]

            # Bounding box
            cv2.rectangle(annotated, (x1, y1), (x2, y2), col, 2, cv2.LINE_AA)

            # Trajectory Trail
            if draw_trails and len(track.history) > 1:
                pts = np.array([[int(p[0]), int(p[1])] for p in track.history], np.int32)
                pts = pts.reshape((-1, 1, 2))
                cv2.polylines(annotated, [pts], False, col, 2, cv2.LINE_AA)
                cv2.circle(annotated, (int(track.centroid[0]), int(track.centroid[1])), 4, (255, 255, 255), -1)

            # Label badge
            lbl = f"ID #{track.track_id} {track.class_name} {int(track.confidence * 100)}%"
            (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.rectangle(annotated, (x1, max(0, y1 - 20)), (x1 + tw + 6, max(20, y1)), col, -1)
            cv2.putText(annotated, lbl, (x1 + 3, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)

        # Top-Right HUD Stats Pill
        hud_text = f"TRACKER: {len(active_tracks)} Active | In: {self.in_count} | Out: {self.out_count}"
        (hw, hh), _ = cv2.getTextSize(hud_text, cv2.FONT_HERSHEY_SIMPLEX, 0.50, 1)
        hud_x = w - hw - 16
        cv2.rectangle(annotated, (hud_x - 8, 8), (w - 8, 34), (10, 14, 32), -1)
        cv2.rectangle(annotated, (hud_x - 8, 8), (w - 8, 34), (56, 189, 248), 1)
        cv2.putText(annotated, hud_text, (hud_x, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (56, 189, 248), 1, cv2.LINE_AA)

        return annotated


# Global Singleton Tracker Instance
_GLOBAL_TRACKER = LyraMultiObjectTracker()


def get_global_tracker() -> LyraMultiObjectTracker:
    """Retrieve singleton tracker instance."""
    return _GLOBAL_TRACKER
