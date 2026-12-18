import json
import re
from pathlib import Path
from typing import Tuple, List, Dict, Any, Optional

import openpyxl
from docx import Document
from PIL import Image, ImageStat
from pptx import Presentation


def sanitize_filename(filename: str) -> str:
    """Sanitize uploaded filename to prevent path traversal and invalid chars."""
    name = Path(filename or "file").name
    name = re.sub(r"[^a-zA-Z0-9._\-\u0400-\u04FF]+", "_", name)
    name = name.lstrip(".")
    return name or "uploaded_file"


async def read_upload_limited(upload_file: Any, max_bytes: int, chunk_size: int = 256 * 1024) -> bytes:
    """Read an UploadFile incrementally and abort immediately if it exceeds max_bytes."""
    chunks: List[bytes] = []
    total = 0
    while True:
        chunk = await upload_file.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("FILE_TOO_LARGE")
        chunks.append(chunk)
    return b"".join(chunks)


def parse_allowed_extensions(allowed_extensions: str) -> List[str]:
    if not allowed_extensions:
        return []
    exts = []
    for raw in allowed_extensions.split(","):
        ext = raw.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = "." + ext
        exts.append(ext)
    return exts


def validate_extension(filename: str, allowed_extensions: str) -> Tuple[bool, str]:
    allowed = parse_allowed_extensions(allowed_extensions)
    if not allowed:
        return True, ""
    ext = Path(filename).suffix.lower()
    if ext not in allowed:
        return (
            False,
            f"Ruxsat etilmagan fayl formati ({ext or 'noma’lum'}). Ruxsat etilgan formatlar: {', '.join(allowed)}",
        )
    return True, ""


def _read_text_file(file_path: Path) -> str:
    raw = file_path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _normalize_text(text: str, case_sensitive: bool = True) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned = [re.sub(r"[ \t]+", " ", line).strip() for line in lines]
    cleaned = [line for line in cleaned if line != ""]
    result = "\n".join(cleaned)
    return result if case_sensitive else result.lower()


def _extract_docx_paragraphs(file_path: Path) -> List[str]:
    doc = Document(str(file_path))
    blocks = []
    for p in doc.paragraphs:
        txt = p.text.strip()
        if txt:
            blocks.append(txt)
    for table in doc.tables:
        for row in table.rows:
            row_vals = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_vals:
                blocks.append(" | ".join(row_vals))
    # Also extract text inside shapes / textboxes (e.g., Word shapes & frames tasks!)
    try:
        for txbx in doc.element.xpath(".//*[local-name()='txbxContent']"):
            texts = txbx.xpath(".//*[local-name()='t']/text()")
            joined = "".join(texts).strip()
            if joined:
                blocks.append(joined)
    except Exception:
        pass
    return blocks


def _extract_pptx_slides(file_path: Path) -> Tuple[int, List[str]]:
    prs = Presentation(str(file_path))
    texts = []
    for slide in prs.slides:
        slide_parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text_frame.text.strip()
                if t:
                    slide_parts.append(t)
            if shape.has_table:
                for row in shape.table.rows:
                    row_vals = [c.text.strip() for c in row.cells if c.text.strip()]
                    if row_vals:
                        slide_parts.append(" | ".join(row_vals))
        if slide_parts:
            texts.append("\n".join(slide_parts))
    return len(prs.slides), texts


def _normalize_cell_value(val: Any) -> str:
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return f"{val:.6g}"
    if isinstance(val, str):
        return re.sub(r"\s+", " ", val).strip()
    return str(val).strip()


def _extract_xlsx_cells(file_path: Path) -> Tuple[Dict[str, str], Dict[str, str]]:
    wb_val = openpyxl.load_workbook(str(file_path), data_only=True, read_only=True)
    wb_frm = openpyxl.load_workbook(str(file_path), data_only=False, read_only=True)

    values_map: Dict[str, str] = {}
    formulas_map: Dict[str, str] = {}

    try:
        for idx, sheet_name in enumerate(wb_val.sheetnames):
            ws_val = wb_val[sheet_name]
            ws_frm = wb_frm[sheet_name]
            for row_idx, (r_val, r_frm) in enumerate(
                zip(ws_val.iter_rows(values_only=True), ws_frm.iter_rows(values_only=True)),
                start=1,
            ):
                for col_idx, (v, f) in enumerate(zip(r_val, r_frm), start=1):
                    col_letter = openpyxl.utils.get_column_letter(col_idx)
                    coord = f"{col_letter}{row_idx}"
                    full_coord = f"{sheet_name}!{coord}"

                    if v is not None:
                        s_val = _normalize_cell_value(v)
                        values_map[full_coord] = s_val
                        if idx == 0:
                            values_map[coord] = s_val
                    if f is not None:
                        s_frm = _normalize_cell_value(f)
                        formulas_map[full_coord] = s_frm
                        if idx == 0:
                            formulas_map[coord] = s_frm
    finally:
        wb_val.close()
        wb_frm.close()

    return values_map, formulas_map


def extract_text_for_plagiarism(file_path: Path) -> Optional[str]:
    ext = file_path.suffix.lower()
    try:
        if ext == ".docx":
            return "\n".join(_extract_docx_paragraphs(file_path))
        if ext == ".xlsx":
            vals, frms = _extract_xlsx_cells(file_path)
            return "\n".join(sorted(set(list(vals.values()) + list(frms.values()))))
        if ext == ".pptx":
            _, slide_texts = _extract_pptx_slides(file_path)
            return "\n".join(slide_texts)
        if ext in (".txt", ".py", ".html", ".htm", ".js", ".css", ".sql", ".csv", ".json"):
            return _read_text_file(file_path)
    except Exception:
        return None
    return None


def _extract_any_text(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    if ext == ".docx":
        return "\n".join(_extract_docx_paragraphs(file_path))
    if ext == ".xlsx":
        vals, frms = _extract_xlsx_cells(file_path)
        combined = list(vals.values()) + list(frms.values())
        return "\n".join(combined)
    if ext == ".pptx":
        _, texts = _extract_pptx_slides(file_path)
        return "\n".join(texts)
    return _read_text_file(file_path)


def verify_submission(
    file_path: Path,
    check_type: str,
    reference_data_json: str,
) -> Tuple[bool, str]:
    """
    Verifies a student's uploaded file against the assignment's criteria.
    Returns (is_correct, feedback_message).
    """
    try:
        ref_data: Dict[str, Any] = json.loads(reference_data_json or "{}")
    except json.JSONDecodeError:
        ref_data = {}

    if check_type == "exact_match":
        return _verify_exact_match(file_path, ref_data)
    elif check_type == "rule_based":
        return _verify_rule_based(file_path, ref_data)
    elif check_type == "document_check":
        return _verify_document_check(file_path, ref_data)
    elif check_type == "media_check":
        return _verify_media_check(file_path, ref_data)
    else:
        return False, "Noma’lum tekshirish turi."


def _verify_exact_match(file_path: Path, ref_data: Dict[str, Any]) -> Tuple[bool, str]:
    case_sensitive = bool(ref_data.get("case_sensitive", False))

    expected_text = ref_data.get("reference_text", "")
    ref_file_path = ref_data.get("reference_file_path")
    if ref_file_path and Path(ref_file_path).exists():
        expected_text = _read_text_file(Path(ref_file_path))

    if not expected_text or not expected_text.strip():
        return False, "Etalon matn kiritilmagan (Admin bilan bog‘laning)."

    try:
        submitted_text = _extract_any_text(file_path)
    except Exception as exc:
        return False, f"Faylni o‘qishda xatolik: {exc}"

    norm_expected = _normalize_text(expected_text, case_sensitive=case_sensitive)
    norm_submitted = _normalize_text(submitted_text, case_sensitive=case_sensitive)

    if norm_submitted == norm_expected:
        return True, "To‘g‘ri! Fayl tarkibi etalon bilan to‘liq mos keldi (+1 ball)."
    return False, "Xato. Fayl tarkibi etalon javob bilan mos kelmadi."


def _verify_rule_based(file_path: Path, ref_data: Dict[str, Any]) -> Tuple[bool, str]:
    rules = ref_data.get("rules", [])
    if not rules:
        return False, "Tekshiruv qoidalari belgilanmagan (Admin bilan bog‘laning)."

    try:
        content = _extract_any_text(file_path)
    except Exception as exc:
        return False, f"Faylni o‘qishda xatolik: {exc}"

    matched = 0
    total = 0

    for rule in rules:
        if isinstance(rule, str):
            val = rule.strip()
            if not val:
                continue
            total += 1
            if val.startswith("regex:"):
                pattern = val[len("regex:") :].strip()
                try:
                    if re.search(pattern, content, re.MULTILINE | re.IGNORECASE):
                        matched += 1
                except re.error:
                    pass
            else:
                if val.lower() in content.lower():
                    matched += 1
        elif isinstance(rule, dict):
            val = str(rule.get("value", "")).strip()
            if not val:
                continue
            total += 1
            r_type = rule.get("type", "contains")
            case_sensitive = bool(rule.get("case_sensitive", False))
            if r_type == "regex":
                flags = re.MULTILINE | (0 if case_sensitive else re.IGNORECASE)
                try:
                    if re.search(val, content, flags):
                        matched += 1
                except re.error:
                    pass
            else:
                if case_sensitive:
                    if val in content:
                        matched += 1
                else:
                    if val.lower() in content.lower():
                        matched += 1

    if total == 0:
        return False, "Tekshiruv qoidalari bo‘sh."

    if matched == total:
        return True, f"To‘g‘ri! Barcha {total} ta shart muvaffaqiyatli bajarildi (+1 ball)."
    return False, f"Xato. Talab qilingan qoidalardan {matched}/{total} tasi bajarildi."


def _verify_document_check(file_path: Path, ref_data: Dict[str, Any]) -> Tuple[bool, str]:
    ext = file_path.suffix.lower()

    if ext == ".xlsx":
        return _verify_xlsx(file_path, ref_data)
    elif ext == ".docx":
        return _verify_docx(file_path, ref_data)
    elif ext == ".pptx":
        return _verify_pptx(file_path, ref_data)
    elif ext in (".png", ".jpg", ".jpeg", ".webp", ".pdf"):
        # Students frequently upload screenshots/photos (.jpg/.png) or exported PDFs of Word/Excel/PPT work
        return _verify_media_check(file_path, ref_data)
    else:
        return False, f"Ushbu fayl formati qo‘llab-quvvatlanmaydi (yuklandi: {ext})."


def _verify_xlsx(file_path: Path, ref_data: Dict[str, Any]) -> Tuple[bool, str]:
    try:
        sub_vals, sub_frms = _extract_xlsx_cells(file_path)
    except Exception as exc:
        return False, f"Excel (.xlsx) faylini o‘qishda xatolik: {exc}"

    all_values_lower = {v.lower().replace(" ", "").replace(",", ".") for v in sub_vals.values()}
    all_formulas_upper = " ".join(sub_frms.values()).upper()

    # Option 1: Flexible required values + optional formula check (ideal for student-built tables!)
    required_values: List[str] = ref_data.get("excel_required_values", [])
    required_formulas: List[str] = ref_data.get("excel_required_formulas", [])
    if required_values or required_formulas:
        val_total = len(required_values)
        val_matched = 0
        for req_v in required_values:
            norm_req = str(req_v).strip().lower().replace(" ", "").replace(",", ".")
            if norm_req in all_values_lower or any(norm_req in v for v in all_values_lower):
                val_matched += 1

        frm_total = len(required_formulas)
        frm_matched = 0
        for req_f in required_formulas:
            if str(req_f).strip().upper() in all_formulas_upper:
                frm_matched += 1

        total = val_total + frm_total
        matched = val_matched + frm_matched
        if matched == total and total > 0:
            return True, f"To‘g‘ri! Excel jadvalidagi barcha {total} ta tekshiruv mezoni tasdiqlandi (+1 ball)."
        return False, f"Xato. Excel jadvalida {matched}/{total} ta talab bajarildi (qiymatlar: {val_matched}/{val_total}, formulalar: {frm_matched}/{frm_total})."

    # Option 2: Explicit expected cells dictionary: {"B2": "150", "C5": "=SUM(A1:A4)"}
    expected_cells: Dict[str, Any] = ref_data.get("excel_cells", {})
    if expected_cells:
        total = 0
        matched = 0
        for coord_raw, expected_raw in expected_cells.items():
            coord = str(coord_raw).strip()
            expected = _normalize_cell_value(expected_raw)
            if not coord:
                continue
            total += 1
            val_actual = sub_vals.get(coord) or sub_vals.get(coord.upper())
            frm_actual = sub_frms.get(coord) or sub_frms.get(coord.upper())

            exp_low = expected.lower()
            if (val_actual is not None and val_actual.lower() == exp_low) or (
                frm_actual is not None and frm_actual.lower() == exp_low
            ):
                matched += 1

        if total == 0:
            return False, "Excel tekshirish kataklari belgilanmagan."
        if matched == total:
            return True, f"To‘g‘ri! Barcha {total} ta Excel katagi etalon bilan mos keldi (+1 ball)."
        return False, f"Xato. Excel kataklaridan {matched}/{total} tasi mos keldi."

    # Option 3: Compare against reference .xlsx file
    ref_file_path = ref_data.get("reference_file_path")
    if ref_file_path and Path(ref_file_path).exists() and Path(ref_file_path).suffix.lower() == ".xlsx":
        try:
            ref_vals, ref_frms = _extract_xlsx_cells(Path(ref_file_path))
        except Exception as exc:
            return False, f"Etalon Excel faylini o‘qishda xatolik: {exc}"

        ref_keys = [k for k in ref_vals.keys() if "!" in k] or list(ref_frms.keys())
        if not ref_keys:
            return False, "Etalon Excel fayli bo‘sh."

        matched = 0
        for k in ref_keys:
            exp_v = ref_vals.get(k, "").lower()
            exp_f = ref_frms.get(k, "").lower()
            act_v = sub_vals.get(k, "").lower()
            act_f = sub_frms.get(k, "").lower()
            if (exp_v and act_v == exp_v) or (exp_f and act_f == exp_f):
                matched += 1

        if matched == len(ref_keys):
            return True, "To‘g‘ri! Excel jadvali etalon fayl bilan to‘liq mos keldi (+1 ball)."
        return False, f"Xato. Excel jadvalida {matched}/{len(ref_keys)} ta katak mos keldi."

    return False, "Excel uchun etalon kataklar yoki etalon fayl belgilanmagan."


def _verify_docx(file_path: Path, ref_data: Dict[str, Any]) -> Tuple[bool, str]:
    try:
        sub_blocks = _extract_docx_paragraphs(file_path)
    except Exception as exc:
        return False, f"Word (.docx) faylini o‘qishda xatolik: {exc}"

    sub_full_text = "\n".join(sub_blocks).lower()

    expected_blocks: List[str] = ref_data.get("docx_blocks", [])
    if expected_blocks:
        clean_expected = [b.strip() for b in expected_blocks if str(b).strip()]
        if not clean_expected:
            return False, "Word tekshirish matn bloklari bo‘sh."
        min_match = max(1, min(int(ref_data.get("min_blocks_match", len(clean_expected))), len(clean_expected)))
        matched = sum(1 for block in clean_expected if block.lower() in sub_full_text)
        if matched >= min_match:
            return True, f"To‘g‘ri! Word hujjatida {matched}/{len(clean_expected)} ta asosiy element topildi (+1 ball)."
        return False, f"Xato. Word hujjatida {matched}/{len(clean_expected)} ta kerakli matn bloki topildi (kamida {min_match} ta kerak)."

    ref_file_path = ref_data.get("reference_file_path")
    if ref_file_path and Path(ref_file_path).exists() and Path(ref_file_path).suffix.lower() == ".docx":
        try:
            ref_blocks = _extract_docx_paragraphs(Path(ref_file_path))
        except Exception as exc:
            return False, f"Etalon Word faylini o‘qishda xatolik: {exc}"

        norm_ref = _normalize_text("\n".join(ref_blocks), case_sensitive=False)
        norm_sub = _normalize_text("\n".join(sub_blocks), case_sensitive=False)
        if norm_ref and norm_sub == norm_ref:
            return True, "To‘g‘ri! Word hujjati etalon bilan to‘liq mos keldi (+1 ball)."
        return False, "Xato. Word hujjati etalon matn bilan mos kelmadi."

    return False, "Word hujjati uchun etalon matn bloklari yoki etalon fayl belgilanmagan."


def _verify_pptx(file_path: Path, ref_data: Dict[str, Any]) -> Tuple[bool, str]:
    try:
        slide_count, slide_texts = _extract_pptx_slides(file_path)
    except Exception as exc:
        return False, f"PowerPoint (.pptx) faylini o‘qishda xatolik: {exc}"

    min_slides = max(1, int(ref_data.get("min_slides", 3)))
    if slide_count < min_slides:
        return False, f"Xato. Taqdimotda kamida {min_slides} ta slayd bo‘lishi kerak (sizda: {slide_count} ta)."

    full_text = "\n".join(slide_texts).lower()
    if len(full_text.strip()) < 15:
        return False, "Xato. Taqdimot slaydlari bo‘sh ko‘rinmoqda."

    required_keywords = ref_data.get("pptx_keywords", [])
    if required_keywords:
        matched = sum(1 for kw in required_keywords if str(kw).strip().lower() in full_text)
        if matched < len(required_keywords):
            return False, f"Xato. Taqdimotda {matched}/{len(required_keywords)} ta talab qilingan bo‘lim topildi."

    return True, f"To‘g‘ri! PowerPoint taqdimoti ({slide_count} ta slayd) muvaffaqiyatli tekshirildi (+1 ball)."


def _verify_media_check(file_path: Path, ref_data: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Validates creative/design/database/form deliverables:
    - Images (.png, .jpg, .jpeg, .webp): validates via Pillow + min dimensions
    - PDF (.pdf): validates PDF signature & non-empty content
    - PowerPoint (.pptx): delegates to _verify_pptx
    - Access DB (.accdb, .mdb): validates Jet/ACE database header
    - Text/Link (.txt): validates required URL pattern (e.g. Google Forms link)
    """
    ext = file_path.suffix.lower()

    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        try:
            with Image.open(str(file_path)) as img:
                img.verify()
            with Image.open(str(file_path)) as img2:
                w, h = img2.size
                gray = img2.convert("L")
                stat = ImageStat.Stat(gray)
                stddev = stat.stddev[0] if stat.stddev else 0.0
            min_w = int(ref_data.get("min_width", 200))
            min_h = int(ref_data.get("min_height", 150))
            if w < min_w or h < min_h:
                return False, f"Xato. Rasm o‘lchami juda kichik ({w}x{h}px). Kamida {min_w}x{min_h}px bo‘lishi kerak."
            if stddev < 4.0:
                return False, "Xato. Yuklangan rasm bo‘sh yoki bir xil rangdan iborat. Iltimos, bajarilgan ish skrinshotini yuklang."
            return True, f"To‘g‘ri! Rasm fayli ({w}x{h}px) muvaffaqiyatli tekshirildi va qabul qilindi (+1 ball)."
        except Exception:
            return False, "Xato. Yuklangan fayl haqiqiy rasm emas yoki shikastlangan."

    if ext == ".pdf":
        raw = file_path.read_bytes()
        if not raw.startswith(b"%PDF-"):
            return False, "Xato. Yuklangan fayl haqiqiy PDF hujjat emas."
        if len(raw) < 1024:
            return False, "Xato. PDF fayl hajmi juda kichik (bo‘sh bo‘lishi mumkin)."
        return True, "To‘g‘ri! PDF fayl muvaffaqiyatli tekshirildi va qabul qilindi (+1 ball)."

    if ext == ".pptx":
        return _verify_pptx(file_path, ref_data)

    if ext in (".accdb", ".mdb"):
        # Microsoft Access ACE/Jet DB signature contains 'Standard ACE DB' or 'Standard Jet DB'
        with file_path.open("rb") as f:
            header = f.read(64)
        if b"Standard ACE DB" in header or b"Standard Jet DB" in header:
            return True, "To‘g‘ri! Microsoft Access ma’lumotlar bazasi fayli qabul qilindi (+1 ball)."
        return False, "Xato. Fayl haqiqiy Microsoft Access (.accdb/.mdb) bazasi emas."

    if ext == ".txt":
        text = _read_text_file(file_path).strip()
        required_substr = ref_data.get("required_url_contains", "")
        if required_substr:
            if any(part.strip().lower() in text.lower() for part in required_substr.split("|")):
                return True, "To‘g‘ri! Havola tasdiqlandi (+1 ball)."
            return False, f"Xato. Fayl ichida haqiqiy havola ({required_substr}) topilmadi."
        if len(text) >= 5:
            return True, "To‘g‘ri! Matn fayli qabul qilindi (+1 ball)."
        return False, "Xato. Fayl tarkibi juda qisqa."

    return False, f"Ushbu format ({ext}) qo‘llab-quvvatlanmaydi."
