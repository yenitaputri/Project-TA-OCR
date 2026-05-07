import sys
import json
import os
import re
import fitz  # PyMuPDF
from PIL import Image, ImageFilter, ImageOps
import pytesseract
import platform

if platform.system() == "Windows":
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def render_page(page, dpi=300):
    zoom = dpi / 72
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    return img


def preprocess_page_for_full_ocr(img: Image.Image):
    return img.convert("L")


def preprocess_for_table_ocr(img: Image.Image):
    img = img.convert("L")
    img = ImageOps.autocontrast(img)
    img = img.resize((img.width * 2, img.height * 2))
    img = img.filter(ImageFilter.SHARPEN)
    return img


def ocr_pdf(pdf_path: str, dpi: int = 300):
    doc = fitz.open(pdf_path)
    texts = []

    for i in range(len(doc)):
        page = doc.load_page(i)
        img = render_page(page, dpi=dpi)
        img = preprocess_page_for_full_ocr(img)
        page_text = pytesseract.image_to_string(img, lang="eng")
        texts.append(f"\n\n===== PAGE {i+1} =====\n{page_text}")

    doc.close()

    return {
        "text": "\n".join(texts),
        "pages": len(texts),
        "dpi_used": dpi
    }


def crop_layanan_table(page_img: Image.Image):
    width, height = page_img.size

    left = int(width * 0.14)
    top = int(height * 0.52)
    right = int(width * 0.95)
    bottom = int(height * 0.66)

    return page_img.crop((left, top, right, bottom))


def crop_layanan_column(table_img: Image.Image):
    w, h = table_img.size

    left = int(w * 0.06)
    top = int(h * 0.22)
    right = int(w * 0.17)
    bottom = int(h * 0.78)

    return table_img.crop((left, top, right, bottom))


def extract_layanan_lines(text: str):
    cleaned_lines = []

    for raw in text.splitlines():
        line = raw.strip()

        if not line:
            continue

        line = re.sub(r'[|_=:"`~]', ' ', line)
        line = re.sub(r'\s+', ' ', line).strip()

        lower = line.lower()

        skip_contains = [
            "layanan", "paket", "alamat", "pic", "lebar", "pendapatan",
            "instalasi", "bulanan", "keterangan", "jumlah", "no"
        ]
        if any(word in lower for word in skip_contains):
            continue

        if re.fullmatch(r'[\d\s\.\,\:\-\+\/]+', line):
            continue

        line = re.sub(r'^\d+\s*', '', line).strip()
        line = re.sub(r'\b\d+\s*[:\.]\s*\d+\b', ' ', line)

        line = re.sub(r'[^A-Za-z0-9\s\+\&\-]', ' ', line)
        line = re.sub(r'\s+', ' ', line).strip()

        if not re.search(r'[A-Za-z]', line):
            continue

        if len(line) < 3:
            continue

        cleaned_lines.append(line)

    merged = []
    buffer = ""

    for line in cleaned_lines:
        words = line.split()

        if not buffer:
            buffer = line
            continue

        if len(buffer.split()) < 2:
            buffer = f"{buffer} {line}".strip()
            continue

        if len(words) <= 2 and len(line) < 15:
            buffer = f"{buffer} {line}".strip()
            continue

        merged.append(buffer)
        buffer = line

    if buffer:
        merged.append(buffer)

    final = []

    for item in merged:
        item = re.sub(r'\s+', ' ', item).strip()

        item = item.replace("Reguier", "Reguler")
        item = item.replace("Eazyv", "Eazy")
        item = item.replace("Eazv", "Eazy")
        item = item.replace("Eazyy", "Eazy")
        item = item.replace("Ea:", "Eazy")

        item = re.sub(r'\bSI1\b', 'HSI', item)
        item = re.sub(r'\bSII\b', 'HSI', item)
        item = re.sub(r'\bHSI1\b', 'HSI', item)

        low = item.lower()

        if 'astinet' in low and 'reguler' in low:
            item = 'AstiNet Reguler'
        elif ('lite' in low) or ('ite' == low) or (' ite' in f' {low}'):
            item = 'AstiNet Lite'
        elif 'antarez' in low or 'eazy' in low or 'hsi' in low or 'si1' in low or 'sii' in low:
            item = 'HSI + Antarez Eazy'

        if item and item not in final:
            final.append(item)

    return final


def extract_layanan_from_third_page(pdf_path: str, dpi: int = 300):
    doc = fitz.open(pdf_path)

    if len(doc) < 3:
        doc.close()
        return {
            "text": "",
            "layanan": []
        }

    page = doc.load_page(2)  # halaman 3
    page_img = render_page(page, dpi=dpi)

    # crop area tabel (full tengah)
    width, height = page_img.size
    table_crop = page_img.crop((
        int(width * 0.05),
        int(height * 0.25),
        int(width * 0.95),
        int(height * 0.65)
    ))

    # crop kolom layanan (kolom ke-2)
    w, h = table_crop.size
    layanan_crop = table_crop.crop((
        int(w * 0.10),
        int(h * 0.15),
        int(w * 0.30),
        int(h * 0.85)
    ))

    layanan_crop = preprocess_for_table_ocr(layanan_crop)

    text = pytesseract.image_to_string(
        layanan_crop,
        lang="eng",
        config='--oem 3 --psm 6'
    )

    lines = []
    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        # buang angka dan noise
        line = re.sub(r'^\d+\s*', '', line)
        line = re.sub(r'[^A-Za-z\s\+]', ' ', line)
        line = re.sub(r'\s+', ' ', line).strip()

        if len(line) < 3:
            continue

        lines.append(line)

    # ambil unik
    layanan = list(dict.fromkeys(lines))

    doc.close()

    return {
        "text": text,
        "layanan": layanan
    }


def crop_nama_pic_area(page_img: Image.Image):
    w, h = page_img.size

    left = int(w * 0.23)
    top = int(h * 0.545)
    right = int(w * 0.47)
    bottom = int(h * 0.585)

    return page_img.crop((left, top, right, bottom))


def clean_nama_pic(text: str):
    text = re.sub(r'\s+', ' ', text).strip()

    # buang label umum yang mungkin ikut kebaca
    text = re.sub(r'^Nama\s+', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(Jabatan|Telepon|Faksimili|E-mail)\b.*$', '', text, flags=re.IGNORECASE)

    # sisakan huruf dan spasi
    text = re.sub(r'[^A-Za-z\s\.\'-]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()

    return text


def extract_nama_pic_from_second_page(pdf_path: str, dpi: int = 300):
    doc = fitz.open(pdf_path)

    if len(doc) < 2:
        doc.close()
        return {
            "text": "",
            "nama_pic": ""
        }

    page = doc.load_page(1)  # halaman 2
    page_img = render_page(page, dpi=dpi)

    nama_img = crop_nama_pic_area(page_img)
    nama_img = preprocess_for_table_ocr(nama_img)

    debug_dir = os.path.join(os.path.dirname(pdf_path), "debug_ocr")
    os.makedirs(debug_dir, exist_ok=True)
    nama_img.save(os.path.join(debug_dir, "nama_pic_area.png"))

    text = pytesseract.image_to_string(
    nama_img,
    lang="eng",
    config='--oem 3 --psm 7'
)

    nama_pic = clean_nama_pic(text)

    doc.close()

    return {
        "text": text,
        "nama_pic": nama_pic
    }


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "No input file"}))
        return

    input_path = sys.argv[1]

    if not os.path.exists(input_path):
        print(json.dumps({"ok": False, "error": "File not found"}))
        return

    ext = os.path.splitext(input_path)[1].lower()

    try:
        if ext == ".pdf":
            full_result = ocr_pdf(input_path, dpi=300)

            # ambil layanan dari halaman 3 / Lampiran I
            layanan_result = extract_layanan_from_third_page(input_path, dpi=300)

            # ambil nama PIC dari halaman 2
            nama_pic_result = extract_nama_pic_from_second_page(input_path, dpi=300)

            print(json.dumps({
                "ok": True,
                "text": full_result["text"],

                # hasil layanan dari kolom layanan halaman 3
                "layanan": layanan_result["layanan"],
                "table_text": layanan_result["text"],
                "layanan_page_text": layanan_result["text"],

                # hasil nama PIC
                "nama_pic_crop": nama_pic_result["nama_pic"],
                "nama_pic_text": nama_pic_result["text"],

                "metrics": {
                    "dpi_used": full_result["dpi_used"],
                    "pages": full_result["pages"]
                }
            }))
            return

        print(json.dumps({"ok": False, "error": "Only PDF supported"}))

    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}))
    
def process_pdf(pdf_path):
    full_result = ocr_pdf(pdf_path, dpi=300)
    layanan_result = extract_layanan_from_third_page(pdf_path, dpi=300)
    nama_pic_result = extract_nama_pic_from_second_page(pdf_path, dpi=300)

    return {
        "ok": True,
        "text": full_result["text"],
        "layanan": layanan_result["layanan"],
        "table_text": layanan_result["text"],
        "layanan_page_text": layanan_result["text"],
        "nama_pic_crop": nama_pic_result["nama_pic"],
        "nama_pic_text": nama_pic_result["text"],
        "metrics": {
            "dpi_used": full_result["dpi_used"],
            "pages": full_result["pages"]
        }
    }

if __name__ == "__main__":
    main()