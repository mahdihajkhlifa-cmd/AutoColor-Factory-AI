import glob
import os
import re
import sys

from PIL import Image
from pypdf import PdfReader

OUT = "output"
EXTRA = os.path.join(OUT, "extra_books")
BOOKS = {
    "Milo_and_Pips_Forest_Adventure.pdf": re.compile(r"^story_(?!art_).+_\d{2}\.png$"),
    "Daily_Educational_Book.pdf": re.compile(r"^edu_(?!art_).+_\d{2}\.png$"),
}
EXPECTED_A4 = (595.0, 842.0)
TOLERANCE = 5.0


def fail(message):
    print(f"::error::{message}")
    raise SystemExit(1)


def validate_page_image(path, story_page=False):
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            if image.size != (1654, 2339):
                fail(f"{path}: wrong image dimensions {image.size}; expected 1654x2339")
            if story_page:
                rgb = image.convert("RGB")
                extrema = rgb.getextrema()
                if not all(channel[0] == channel[1] for channel in extrema):
                    fail(f"{path}: story page contains color; expected black-and-white line art")
                # Every channel must be strictly black or white after thresholding.
                colors = rgb.getcolors(maxcolors=3)
                if colors is None or any(color not in ((0, 0, 0), (255, 255, 255)) for _, color in colors):
                    fail(f"{path}: story page is not clean two-tone black-and-white")
    except SystemExit:
        raise
    except Exception as exc:
        fail(f"{path}: unreadable or corrupt image ({exc})")


def main():
    errors = []
    for pdf_name, pattern in BOOKS.items():
        pdf_path = os.path.join(OUT, pdf_name)
        if not os.path.isfile(pdf_path):
            errors.append(f"Missing PDF: {pdf_path}")
            continue
        if os.path.getsize(pdf_path) < 10_000:
            errors.append(f"PDF is unexpectedly small: {pdf_path}")
            continue

        page_images = sorted(
            path for path in glob.glob(os.path.join(EXTRA, "*.png"))
            if pattern.match(os.path.basename(path))
        )
        if not page_images:
            errors.append(f"No generated interior page images found for {pdf_name}")
            continue

        is_story = pdf_name.startswith("Milo_")
        try:
            for path in page_images:
                validate_page_image(path, story_page=is_story)
            reader = PdfReader(pdf_path, strict=True)
            if reader.is_encrypted:
                errors.append(f"{pdf_name}: PDF is encrypted")
                continue
            expected_pages = len(page_images) + 1  # one cover plus all interior pages
            if len(reader.pages) != expected_pages:
                errors.append(
                    f"{pdf_name}: has {len(reader.pages)} PDF pages, "
                    f"but expected {expected_pages} (cover + {len(page_images)} interiors)"
                )
                continue
            for index, page in enumerate(reader.pages, 1):
                width = float(page.mediabox.width)
                height = float(page.mediabox.height)
                if abs(width - EXPECTED_A4[0]) > TOLERANCE or abs(height - EXPECTED_A4[1]) > TOLERANCE:
                    errors.append(f"{pdf_name}: page {index} is not A4 ({width:.1f} x {height:.1f} pt)")
                    break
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
