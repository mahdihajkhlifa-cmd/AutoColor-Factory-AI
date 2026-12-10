import json
import os
import sys

from PIL import Image
from pypdf import PdfReader

OUT = "output"
MANIFEST = os.path.join(OUT, "book_validation_manifest.json")
BOOKS = (
    "Daily_Story_Coloring_Book.pdf",
    "Daily_Educational_Book.pdf",
)
EXPECTED_A4 = (595.0, 842.0)
TOLERANCE = 5.0


def fail(message):
    print(f"::error::{message}")
    raise SystemExit(1)


def validate_page_image(path, story_page=False):
    if not os.path.isfile(path):
        fail(f"Missing generated page image: {path}")
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            if image.size != (1654, 2339):
                fail(f"{path}: wrong image dimensions {image.size}; expected 1654x2339")
            rgb = image.convert("RGB")
            extrema = rgb.getextrema()
            if not (extrema[0] == extrema[1] == extrema[2]):
                fail(f"{path}: interior page contains color; expected black-and-white line art")
            colors = rgb.getcolors(maxcolors=3)
            if colors is None or any(color not in ((0, 0, 0), (255, 255, 255)) for _, color in colors):
                fail(f"{path}: interior page is not clean two-tone black-and-white")
    except SystemExit:
        raise
    except Exception as exc:
        fail(f"{path}: unreadable or corrupt image ({exc})")


def main():
    if not os.path.isfile(MANIFEST):
        fail(f"Missing validation manifest: {MANIFEST}")
    try:
        with open(MANIFEST, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    except Exception as exc:
        fail(f"Cannot read validation manifest: {exc}")

    errors = []
    # Verify the educational book belongs to one of the ten approved series.
    metadata_path = os.path.join("output", "extra_books", "educational_book_metadata.json")
    educational_meta = {}
    approved_series = {
        "Cute Animals", "Dinosaurs", "Cars and Vehicles",
        "Unicorns and Magical Creatures", "Mermaids", "Ocean Animals",
        "Princesses and Fairies", "Space and Planets", "Farm Animals",
        "Butterflies and Flowers",
    }
    try:
        with open(metadata_path, "r", encoding="utf-8") as handle:
            educational_meta = json.load(handle)
        if educational_meta.get("series") not in approved_series:
            errors.append("Educational book does not use one of the ten approved series")
        meta_items = educational_meta.get("items")
        if not isinstance(meta_items, list) or not 5 <= len(meta_items) <= 12:
            errors.append("Educational book must contain 5 to 12 named single-subject pages")
        elif len(set(meta_items)) != len(meta_items):
            errors.append("Educational book contains duplicate page subjects")
    except Exception as exc:
        errors.append(f"Cannot validate educational series metadata: {exc}")

    for pdf_name in BOOKS:
        pdf_path = os.path.join(OUT, pdf_name)
        if not os.path.isfile(pdf_path):
            errors.append(f"Missing PDF: {pdf_path}")
            continue
        if os.path.getsize(pdf_path) < 10_000:
            errors.append(f"PDF is unexpectedly small: {pdf_path}")
            continue

        page_paths = manifest.get(pdf_name)
        if not isinstance(page_paths, list) or not page_paths:
            errors.append(f"Manifest has no interior pages for {pdf_name}")
            continue

        is_story = pdf_name == "Daily_Story_Coloring_Book.pdf"
        if not is_story:
            if isinstance(educational_meta.get("items"), list) and len(page_paths) != len(educational_meta["items"]):
                errors.append(f"{pdf_name}: page count does not match the educational subject list")
                continue
        if is_story and len(page_paths) != 8:
            errors.append(f"{pdf_name}: expected exactly 8 story interiors, found {len(page_paths)}")
            continue
        try:
            for relative_path in page_paths:
                image_path = os.path.normpath(os.path.join(OUT, relative_path))
                if os.path.commonpath([os.path.abspath(OUT), os.path.abspath(image_path)]) != os.path.abspath(OUT):
                    fail(f"Unsafe image path in manifest: {relative_path}")
                validate_page_image(image_path, story_page=is_story)

            reader = PdfReader(pdf_path, strict=True)
            if reader.is_encrypted:
                errors.append(f"{pdf_name}: PDF is encrypted")
                continue
            expected_pages = len(page_paths) + 1
            if len(reader.pages) != expected_pages:
                errors.append(
                    f"{pdf_name}: has {len(reader.pages)} PDF pages, "
                    f"but expected {expected_pages} (cover + {len(page_paths)} interiors)"
                )
                continue
            bad_size = False
            for index, page in enumerate(reader.pages, 1):
                width = float(page.mediabox.width)
                height = float(page.mediabox.height)
                if abs(width - EXPECTED_A4[0]) > TOLERANCE or abs(height - EXPECTED_A4[1]) > TOLERANCE:
                    errors.append(f"{pdf_name}: page {index} is not A4 ({width:.1f} x {height:.1f} pt)")
                    bad_size = True
                    break
            if not bad_size:
                print(f"PASS: {pdf_name} — {len(reader.pages)} valid A4 pages")
        except SystemExit:
            raise
        except Exception as exc:
            errors.append(f"{pdf_name}: PDF validation failed ({exc})")

    if errors:
        for error in errors:
            print(f"::error::{error}")
        raise SystemExit(1)
    print("ALL CHECKS PASSED: both PDFs and their interior page images are valid.")


if __name__ == "__main__":
    main()
