"""
=============================================================================
Lyra AI Platform — Optical Character Recognition & Table Cleaning Engine
Supports 100% offline document OCR, table grid detection, cell extraction,
and automated tabular data cleaning (CSV / JSON / Markdown export).
=============================================================================
"""

import os
import cv2
import re
import csv
import io
import time
import base64
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Optional OCR backends
_HAS_EASYOCR = False
_EASYOCR_READER = None
try:
    import easyocr
    _HAS_EASYOCR = True
except Exception:
    _HAS_EASYOCR = False

_HAS_PYTESSERACT = False
try:
    import pytesseract
    _HAS_PYTESSERACT = True
except Exception:
    _HAS_PYTESSERACT = False


def get_easyocr_reader():
    global _EASYOCR_READER, _HAS_EASYOCR
    if _HAS_EASYOCR and _EASYOCR_READER is None:
        try:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'models_ocr'))
            model_dir = os.path.join(base_dir, 'model')
            user_dir = os.path.join(base_dir, 'user_network')
            os.makedirs(model_dir, exist_ok=True)
            os.makedirs(user_dir, exist_ok=True)
            craft_file = os.path.join(model_dir, "craft_mlt_25k.pth")
            need_download = not os.path.exists(craft_file)
            use_gpu = False
            try:
                import torch
                use_gpu = torch.cuda.is_available()
            except Exception:
                pass
            _EASYOCR_READER = easyocr.Reader(
                ['en'],
                gpu=use_gpu,
                verbose=False,
                model_storage_directory=model_dir,
                user_network_directory=user_dir,
                download_enabled=need_download
            )
        except Exception as e:
            print(f"[Table OCR] EasyOCR load warning: {e}")
            _EASYOCR_READER = None
    return _EASYOCR_READER


# ---------------- BUILT-IN OFFLINE CHAR RECOGNIZER & TEMPLATES ----------------
_ALPHANUM_TEMPLATES = None

def _init_font_templates():
    global _ALPHANUM_TEMPLATES
    if _ALPHANUM_TEMPLATES is not None:
        return _ALPHANUM_TEMPLATES

    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.-_/:$()%#+,"
    templates = {}
    try:
        font = ImageFont.load_default()
        for ch in chars:
            img = Image.new('L', (28, 36), color=0)
            draw = ImageDraw.Draw(img)
            draw.text((6, 6), ch, font=font, fill=255)
            arr = np.array(img, dtype=np.uint8)
            # Find bounding box of character
            coords = cv2.findNonZero(arr)
            if coords is not None:
                x, y, w, h = cv2.boundingRect(coords)
                cropped = arr[y:y+h, x:x+w]
                resized = cv2.resize(cropped, (16, 24))
                templates[ch] = resized
    except Exception:
        pass

    _ALPHANUM_TEMPLATES = templates
    return templates


def recognize_char_image(char_patch, templates):
    """Recognize a single character patch using template similarity score."""
    if not templates:
        return "?"

    resized = cv2.resize(char_patch, (16, 24))
    best_char = "?"
    best_score = -1.0

    for ch, tmpl in templates.items():
        res = cv2.matchTemplate(resized, tmpl, cv2.TM_CCOEFF_NORMED)
        score = float(res[0][0])
        if score > best_score:
            best_score = score
            best_char = ch

    if best_score < 0.40:
        return ""
    return best_char


def extract_text_from_roi_built_in(roi):
    """
    Built-in OCR recognition for a table cell or text ROI:
    Uses adaptive binarization, connected components segmentation, and font matching.
    """
    if roi is None or roi.size == 0:
        return ""

    if len(roi.shape) == 3:
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    else:
        gray = roi.copy()

    # Contrast enhancement & thresholding
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    thresh = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 6
    )

    templates = _init_font_templates()

    # Find connected components (characters)
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(thresh, connectivity=8)

    chars_info = []
    h_roi, w_roi = gray.shape

    for i in range(1, num_labels):
        x = stats[i, cv2.CC_STAT_LEFT]
        y = stats[i, cv2.CC_STAT_TOP]
        w = stats[i, cv2.CC_STAT_WIDTH]
        h = stats[i, cv2.CC_STAT_HEIGHT]
        area = stats[i, cv2.CC_STAT_AREA]

        # Filter noise & non-characters
        if h < 6 or w < 2 or area < 10 or h > h_roi * 0.95 or w > w_roi * 0.95:
            continue

        char_patch = thresh[y:y+h, x:x+w]
        ch = recognize_char_image(char_patch, templates)
        if ch:
            chars_info.append({"char": ch, "x": x, "y": y, "w": w, "h": h})

    if not chars_info:
        return ""

    # Sort characters left-to-right (and top-to-bottom for multi-line)
    chars_info.sort(key=lambda item: (item["y"] // 12, item["x"]))

    word_parts = []
    last_x = None

    for item in chars_info:
        if last_x is not None and (item["x"] - last_x) > 16:
            word_parts.append(" ")
        word_parts.append(item["char"])
        last_x = item["x"] + item["w"]

    return clean_ocr_string("".join(word_parts))


def clean_ocr_string(raw_text):
    """Cleans up raw OCR noise, extra spaces, and common misread characters."""
    if not raw_text:
        return ""
    text = str(raw_text).strip()
    text = re.sub(r'[\r\n]+', ' ', text)
    text = re.sub(r'\s{2,}', ' ', text)
    # Fix common misread currency and math characters
    text = re.sub(r'\(\$1\b', '($)', text)
    text = re.sub(r'(?<=\d)\s*O(?=\d)', '0', text)
    text = re.sub(r'(?<=\d)\s*l(?=\d)', '1', text)
    # Strip stray border pipes
    text = text.strip('|').strip()
    return text


def detect_table_grid_and_cells(image_np):
    """
    Detects table boundary, horizontal and vertical grid lines,
    and returns sorted bounding boxes of table cells: [(x, y, w, h)].
    """
    if len(image_np.shape) == 3:
        gray = cv2.cvtColor(image_np, cv2.COLOR_BGR2GRAY)
    else:
        gray = image_np.copy()

    # Binarize inverted
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 4
    )

    h_img, w_img = gray.shape

    # Horizontal line kernel
    scale = max(20, w_img // 40)
    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (scale, 1))
    horiz_lines = cv2.erode(thresh, horiz_kernel, iterations=1)
    horiz_lines = cv2.dilate(horiz_lines, horiz_kernel, iterations=1)

    # Vertical line kernel
    scale_v = max(15, h_img // 35)
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, scale_v))
    vert_lines = cv2.erode(thresh, vert_kernel, iterations=1)
    vert_lines = cv2.dilate(vert_lines, vert_kernel, iterations=1)

    # Table grid mask = horizontal + vertical
    grid_mask = cv2.add(horiz_lines, vert_lines)

    # Find cell contours
    contours, _ = cv2.findContours(grid_mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

    cells = []
    min_cell_area = 250
    max_cell_area = (h_img * w_img) * 0.70

    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        area = w * h
        if min_cell_area < area < max_cell_area and w > 20 and h > 14:
            cells.append((x, y, w, h))

    # Remove duplicates / nearly identical overlapping boxes
    filtered_cells = []
    for c in cells:
        x1, y1, w1, h1 = c
        is_dup = False
        for f in filtered_cells:
            x2, y2, w2, h2 = f
            if abs(x1 - x2) < 8 and abs(y1 - y2) < 8 and abs(w1 - w2) < 10 and abs(h1 - h2) < 10:
                is_dup = True
                break
        if not is_dup:
            filtered_cells.append(c)

    return filtered_cells, grid_mask


def structure_cells_into_table(cells, img_bgr):
    """
    Clusters bounding boxes into rows and columns, extracts text inside each cell,
    and cleans into a structured 2D table matrix.
    Uses fast single-pass global OCR detection with spatial cell mapping.
    """
    if not cells:
        return [], []

    # Sort cells top-to-bottom
    cells.sort(key=lambda c: c[1])

    rows = []
    curr_row = []
    curr_y = None
    y_threshold = 12

    for c in cells:
        x, y, w, h = c
        if curr_y is None or abs(y - curr_y) <= y_threshold:
            curr_row.append(c)
            if curr_y is None:
                curr_y = y
            else:
                curr_y = (curr_y + y) // 2
        else:
            # Sort current row left-to-right
            curr_row.sort(key=lambda c: c[0])
            rows.append(curr_row)
            curr_row = [c]
            curr_y = y

    if curr_row:
        curr_row.sort(key=lambda c: c[0])
        rows.append(curr_row)

    # 1-pass global OCR recognition for speed & contextual accuracy
    reader = get_easyocr_reader()
    global_detections = []
    if reader is not None:
        try:
            raw_dets = reader.readtext(img_bgr, detail=1)
            for det in raw_dets:
                bbox, text, conf = det
                # Calculate centroid
                cx = sum(p[0] for p in bbox) / 4.0
                cy = sum(p[1] for p in bbox) / 4.0
                global_detections.append({
                    "text": str(text).strip(),
                    "conf": float(conf),
                    "cx": cx,
                    "cy": cy,
                    "box": bbox
                })
        except Exception as e:
            print(f"[Table OCR] Global OCR error: {e}")
            global_detections = []

    # Map text tokens into cells
    table_matrix = []
    cell_metadata = []

    for r_idx, row in enumerate(rows):
        row_texts = []
        for c_idx, cell in enumerate(row):
            x, y, w, h = cell
            margin = 3

            # Find all global OCR detections inside this cell
            matched_tokens = []
            for d in global_detections:
                if (x - margin <= d["cx"] <= x + w + margin) and (y - margin <= d["cy"] <= y + h + margin):
                    matched_tokens.append(d)

            cell_text = ""
            if matched_tokens:
                # Sort left-to-right
                matched_tokens.sort(key=lambda t: t["cx"])
                cell_text = " ".join(t["text"] for t in matched_tokens)
            else:
                # Fallback to local ROI extraction if global detection missed it
                pad = 2
                x_start = max(0, x + pad)
                y_start = max(0, y + pad)
                x_end = min(img_bgr.shape[1], x + w - pad)
                y_end = min(img_bgr.shape[0], y + h - pad)
                roi = img_bgr[y_start:y_end, x_start:x_end]
                cell_text = extract_text_from_roi_built_in(roi)

            cleaned = clean_ocr_string(cell_text)
            row_texts.append(cleaned)
            cell_metadata.append({
                "row": r_idx,
                "col": c_idx,
                "box": [int(x), int(y), int(w), int(h)],
                "text": cleaned
            })

        table_matrix.append(row_texts)

    # Post-process columns (e.g. convert isolated 'I' or 'l' in quantity/ID columns to '1')
    cleaned_matrix = clean_table_matrix(table_matrix)
    return cleaned_matrix, cell_metadata


def clean_table_matrix(matrix):
    """
    Cleans 2D table matrix:
    - Removes completely empty rows
    - Pads rows to matching column width
    - Detects numeric columns and fixes common single-letter OCR misreads ('I' -> '1', 'l' -> '1', 'O' -> '0')
    - Cleans headers
    """
    if not matrix:
        return []

    # Filter empty rows
    filtered = [r for r in matrix if any(cell.strip() for cell in r)]
    if not filtered:
        return []

    max_cols = max(len(r) for r in filtered)

    cleaned = []
    for row in filtered:
        padded = row + [""] * (max_cols - len(row))
        cleaned_row = [c.strip() for c in padded]
        cleaned.append(cleaned_row)

    if not cleaned:
        return []

    # Clean header row (row 0)
    for c in range(len(cleaned[0])):
        val = cleaned[0][c]
        if not val:
            cleaned[0][c] = f"Column_{c+1}"
        else:
            val = re.sub(r'\(\$1$', '($)', val)
            cleaned[0][c] = val

    # Analyze data rows for numeric columns
    num_rows = len(cleaned)
    if num_rows > 1:
        for c in range(max_cols):
            numeric_votes = 0
            total_non_empty = 0
            for r in range(1, num_rows):
                val = cleaned[r][c]
                if val:
                    total_non_empty += 1
                    # Test if number or currency or single I/1
                    if re.match(r'^\$?\d+(\.\d+)?$', val) or val in ("1", "I", "l", "|", "0", "O"):
                        numeric_votes += 1

            # If column is predominantly numeric
            if total_non_empty > 0 and (numeric_votes / total_non_empty) >= 0.5:
                for r in range(1, num_rows):
                    val = cleaned[r][c]
                    if val in ("I", "l", "|", "i"):
                        cleaned[r][c] = "1"
                    elif val in ("O", "o") and total_non_empty > 1:
                        cleaned[r][c] = "0"
                    elif val.startswith("I") and len(val) > 1 and val[1:].isdigit():
                        cleaned[r][c] = "1" + val[1:]

    # Auto-clean row sequence for item / index columns
    if cleaned and cleaned[0]:
        header_col0 = cleaned[0][0].lower().strip()
        if any(k in header_col0 for k in ["item", "idx", "index", "#", "sr", "s.no"]):
            for r in range(1, num_rows):
                val = cleaned[r][0]
                if not val or val in ("1", "I", "l", "|", "i") or not val.isdigit():
                    cleaned[r][0] = str(r)

    return cleaned


def table_to_csv_string(matrix):
    """Converts 2D table matrix to RFC-4180 compliant CSV string."""
    output = io.StringIO()
    writer = csv.writer(output)
    for row in matrix:
        writer.writerow(row)
    return output.getvalue()


def table_to_records(matrix):
    """Converts 2D table matrix into list of dict records."""
    if len(matrix) < 2:
        return []

    headers = matrix[0]
    records = []
    for row in matrix[1:]:
        rec = {}
        for idx, h in enumerate(headers):
            rec[h] = row[idx] if idx < len(row) else ""
        records.append(rec)
    return records


def table_to_markdown(matrix):
    """Converts 2D table matrix to GitHub-Flavored Markdown table."""
    if not matrix:
        return ""

    headers = matrix[0]
    md_lines = []
    md_lines.append("| " + " | ".join(headers) + " |")
    md_lines.append("| " + " | ".join(["---"] * len(headers)) + " |")

    for row in matrix[1:]:
        md_lines.append("| " + " | ".join(row) + " |")

    return "\n".join(md_lines)


def process_image_table_ocr(image_input):
    """
    Main entry point for Table Extraction & Cleaning.
    Input: image path, PIL image, or numpy array.
    Output: Comprehensive JSON-serializable dictionary.
    """
    start_time = time.time()

    if isinstance(image_input, str):
        img_bgr = cv2.imread(image_input)
        if img_bgr is None:
            raise ValueError(f"Could not load image from path: {image_input}")
    elif isinstance(image_input, np.ndarray):
        img_bgr = image_input
    elif isinstance(image_input, Image.Image):
        img_bgr = cv2.cvtColor(np.array(image_input), cv2.COLOR_RGB2BGR)
    else:
        raise TypeError("Invalid image input type")

    # 1. Detect Grid & Cells
    cells, grid_mask = detect_table_grid_and_cells(img_bgr)

    # 2. Extract Text & Clean into Table Matrix
    cleaned_table, cell_metadata = structure_cells_into_table(cells, img_bgr)

    # 3. Create Annotated Visualization Image
    annotated = img_bgr.copy()
    for c in cell_metadata:
        x, y, w, h = c["box"]
        # Draw clean border around each cell
        cv2.rectangle(annotated, (x, y), (x + w, y + h), (6, 182, 212), 1)
        if c["row"] == 0:
            # Highlight header
            overlay = annotated.copy()
            cv2.rectangle(overlay, (x, y), (x + w, y + h), (37, 99, 235), -1)
            cv2.addWeighted(overlay, 0.15, annotated, 0.85, 0, annotated)

    # Encode annotated image to JPEG base64
    _, buf = cv2.imencode('.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
    b64_img = f"data:image/jpeg;base64,{base64.b64encode(buf).decode('utf-8')}"

    latency_ms = round((time.time() - start_time) * 1000, 1)

    headers = cleaned_table[0] if cleaned_table else []
    rows = cleaned_table[1:] if len(cleaned_table) > 1 else []
    records = table_to_records(cleaned_table)
    csv_str = table_to_csv_string(cleaned_table)
    markdown_str = table_to_markdown(cleaned_table)

    # If no strict grid was found, fallback to line-level full OCR
    if not cleaned_table:
        full_text = extract_text_from_roi_built_in(img_bgr)
        return {
            "success": True,
            "has_table": False,
            "latency_ms": latency_ms,
            "message": "Processed document with Full-Text OCR (No structured grid detected)",
            "raw_text": full_text,
            "headers": ["Document Text"],
            "rows": [[full_text]],
            "records": [{"Document Text": full_text}],
            "csv": f'"Document Text"\n"{full_text}"',
            "markdown": f"| Document Text |\n| --- |\n| {full_text} |",
            "cells_count": 0,
            "rows_count": 1,
            "cols_count": 1,
            "annotated_image": b64_img
        }

    return {
        "success": True,
        "has_table": True,
        "latency_ms": latency_ms,
        "message": f"Successfully extracted table with {len(rows)} rows and {len(headers)} columns",
        "headers": headers,
        "rows": rows,
        "records": records,
        "csv": csv_str,
        "markdown": markdown_str,
        "cells_count": len(cell_metadata),
        "rows_count": len(rows),
        "cols_count": len(headers),
        "annotated_image": b64_img
    }
