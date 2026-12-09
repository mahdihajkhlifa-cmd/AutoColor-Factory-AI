
import os
import io
import base64
import json
import requests

from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader


ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN")

MODEL = "@cf/black-forest-labs/flux-1-schnell"

API_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{ACCOUNT_ID}/ai/run/{MODEL}"
)

OUTPUT = "output"
IMAGES = os.path.join(OUTPUT, "images")

os.makedirs(IMAGES, exist_ok=True)

# 14 different animals and their natural environments
ANIMALS = [
    ("LION", "a friendly lion standing in a simple African savanna with a few acacia trees, grass and a sun"),
    ("FOX", "a friendly fox standing in a woodland with a few trees, flowers and mushrooms"),
    ("ELEPHANT", "a friendly elephant beside a river with a few tropical trees and large leaves"),
    ("GIRAFFE", "a friendly giraffe in a savanna with a few acacia trees and grass"),
    ("RABBIT", "a friendly rabbit in a garden with carrots, flowers and a small tree"),
    ("PANDA", "a friendly panda in a bamboo forest with a few bamboo plants"),
    ("BEAR", "a friendly bear in a forest clearing with pine trees and a few rocks"),
    ("TIGER", "a friendly tiger in a tropical forest with large leaves and a few plants"),
    ("TURTLE", "a friendly sea turtle swimming underwater near a few fish and simple coral"),
    ("DOLPHIN", "a friendly dolphin jumping above ocean waves with a few fish"),
    ("PENGUIN", "a friendly penguin standing on ice near the ocean with simple snowy mountains"),
    ("OWL", "a friendly owl sitting on a tree branch with a moon and a few leaves"),
    ("HORSE", "a friendly horse standing in a meadow with flowers and a few trees"),
    ("DEER", "a friendly deer standing in a forest clearing with trees and grass"),
]

PAGE_W = 1654
PAGE_H = 2339

FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
]


def get_font(size):
    for path in FONT_PATHS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def cloudflare_image(prompt, filename):
    if not ACCOUNT_ID or not API_TOKEN:
        raise RuntimeError("Cloudflare secrets are missing")

    # Retry with the SAME animal and habitat instructions. Never fall back
    # to a generic prompt that could generate the wrong subject.
    prompts = [
        prompt,
        prompt + (
            " STRICT REQUIREMENTS: exactly the named animal described above; "
            "one animal only; black ink outlines on pure white paper; "
            "absolutely no color, gray, shading, filled areas, extra objects "
            "floating in the air, circles, balloons, or text."
        )
    ]

    last_error = None

    for attempt, current_prompt in enumerate(prompts, 1):
        print(f"Image attempt {attempt}: {filename}")

        try:
            response = requests.post(
                API_URL,
                headers={
                    "Authorization": f"Bearer {API_TOKEN}",
                    "Content-Type": "application/json"
                },
                json={
                    "prompt": current_prompt,
                    "steps": 4
                },
                timeout=180
            )

            if not response.ok:
                print("Cloudflare status:", response.status_code)
                print("Cloudflare response:", response.text[:3000])
                last_error = response.text

                # A 429 means the account is rate-limited: stop immediately.
                if response.status_code == 429:
                    raise RuntimeError(
                        "Cloudflare returned HTTP 429 (rate limit). "
                        "Stopping now; wait before starting another run."
                    )

                # Retry only temporary server errors, not other client errors.
                if response.status_code >= 500 and attempt == 1:
                    continue

                response.raise_for_status()

            data = response.json()

            if not data.get("success", False):
                last_error = str(data.get("errors"))
                print("Cloudflare errors:", last_error)
                continue

            encoded = data.get("result", {}).get("image")

            if not encoded:
                last_error = "No image in API response"
                continue

            raw = base64.b64decode(encoded, validate=True)

            with Image.open(io.BytesIO(raw)) as source:
                image = source.convert("RGB")

            image.save(filename, "PNG")
            return filename

        except requests.exceptions.RequestException as error:
            last_error = str(error)
            print("Request error:", last_error)

            if attempt == 2:
                raise

    raise RuntimeError(
        f"Image generation failed for {filename}: {last_error}"
    )


def normalize_coloring_line_art(image):
    """
    Convert generated artwork into clean black-and-white coloring art.
    Saturated colored pixels are removed to white; neutral dark outlines
    are retained as black. This also removes beige/gray fills.
    """
    hsv = image.convert("HSV")
    pixels = list(hsv.getdata())
    cleaned = []

    for hue, saturation, value in pixels:
        if saturation > 35:
            cleaned.append((255, 255, 255))
        elif value < 180:
            cleaned.append((0, 0, 0))
        else:
            cleaned.append((255, 255, 255))

    result = Image.new("RGB", hsv.size, "white")
    result.putdata(cleaned)
    return result


def make_coloring_page(animal_name, description, index):
    raw_path = os.path.join(IMAGES, f"raw_{index:02d}.png")
    page_path = os.path.join(IMAGES, f"page_{index:02d}.png")

    # Reuse completed pages on normal runs. Set FORCE_REGENERATE=true
    # to deliberately rebuild every page.
    if os.path.isfile(page_path) and os.environ.get("FORCE_REGENERATE", "").lower() != "true":
        try:
            with Image.open(page_path) as existing:
                existing.verify()
            print("Reusing existing coloring page:", animal_name)
            return page_path
        except Exception:
            print("Existing page is invalid; regenerating:", animal_name)

    prompt = (
        "Portrait vertical printable children's coloring book page. "
        f"Main subject: {description}. "
        "Beautiful friendly animal with natural recognizable anatomy, "
        "large and centered, full body visible. "
        "Surrounding environment is clearly visible but simple: "
        "only a few large trees, plants, rocks, flowers or landscape "
        "elements that belong to this animal's habitat. "
        "Cute expressive face, attractive storybook illustration, "
        "bold clean smooth black outlines, consistent line thickness, "
        "large enclosed areas that are easy for children ages 4 to 8 "
        "to color. Pure white background, black ink line art only. "
        "No gray, no shading, no filled black areas, no color, "
        "no words, no letters, no border, no watermark. "
        "Leave clear empty white space across the top for a title."
    )

    cloudflare_image(prompt, raw_path)

    with Image.open(raw_path) as source:
        drawing = normalize_coloring_line_art(source.convert("RGB"))

    # Make a portrait A4-style page
    page = Image.new("RGB", (PAGE_W, PAGE_H), "white")

    # Reserve top space for the animal's name
    area = (80, 330, PAGE_W - 80, PAGE_H - 55)
    max_width = area[2] - area[0]
    max_height = area[3] - area[1]

    fitted = ImageOps.contain(
        drawing,
        (max_width, max_height),
        method=Image.Resampling.LANCZOS
    )

    x = (PAGE_W - fitted.width) // 2
    y = area[1] + (max_height - fitted.height) // 2

    page.paste(fitted, (x, y))

    # Add a large hollow outline animal name
    draw = ImageDraw.Draw(page)

    font_size = 190
    font = get_font(font_size)

    while font_size > 65:
        font = get_font(font_size)
        box = draw.textbbox(
            (0, 0),
            animal_name,
            font=font,
            stroke_width=5
        )
        if box[2] - box[0] <= PAGE_W - 150:
            break
        font_size -= 8

    box = draw.textbbox(
        (0, 0),
        animal_name,
        font=font,
        stroke_width=5
    )

    text_width = box[2] - box[0]
    text_height = box[3] - box[1]

    text_x = (PAGE_W - text_width) // 2 - box[0]
    text_y = 65 - box[1] + (180 - text_height) // 2

    draw.text(
        (text_x, text_y),
        animal_name,
        font=font,
        fill="white",
        stroke_width=7,
        stroke_fill="black"
    )

    page.save(page_path, "PNG")
    print("Coloring page ready:", animal_name)

    return page_path


def make_cover():
    raw_path = os.path.join(IMAGES, "raw_cover.png")
    cover_path = os.path.join(OUTPUT, "cover.png")

    prompt = (
        "Premium portrait children's coloring book COVER ART, no typography. "
        "A joyful harmonious group of six cute recognizable animals: lion cub, "
        "elephant, fox, giraffe, panda and rabbit, gathered together in a lush "
        "storybook meadow. Beautiful layered composition, expressive friendly "
        "faces, polished high-end picture-book illustration, rich vibrant "
        "colors, warm golden sunlight, flowers, butterflies, leafy framing "
        "details and a few subtle coloring pencils near the lower corners. "
        "Keep the upper quarter calm and uncluttered for a large title; keep "
        "the animals in the middle and lower two-thirds. Professional retail "
        "book-cover art, crisp detail, balanced composition. No words, no "
        "letters, no logos, no watermark."
    )

    if not os.path.isfile(raw_path):
        cloudflare_image(prompt, raw_path)

    with Image.open(raw_path) as source:
        art = ImageOps.fit(
            source.convert("RGB"),
            (PAGE_W, PAGE_H),
            method=Image.Resampling.LANCZOS
        )

    cover = art.convert("RGBA")
    # Soft translucent title zone keeps the artwork visible while ensuring legibility.
    shade = Image.new("RGBA", cover.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    sd.rounded_rectangle(
        (58, 55, PAGE_W - 58, 430),
        radius=58,
        fill=(255, 255, 255, 226),
        outline=(255, 255, 255, 245),
        width=8
    )
    cover = Image.alpha_composite(cover, shade)
    draw = ImageDraw.Draw(cover)

    def fit_font(text, max_width, start_size, minimum=48):
        size = start_size
        while size > minimum:
            candidate = get_font(size)
            if draw.textbbox((0, 0), text, font=candidate, stroke_width=3)[2] <= max_width:
                return candidate
            size -= 4
        return get_font(minimum)

    title = "MY AMAZING ANIMALS"
    subtitle = "COLORING BOOK"
    title_font = fit_font(title, PAGE_W - 190, 116)
    subtitle_font = fit_font(subtitle, PAGE_W - 220, 88)
    draw.text(
        (PAGE_W // 2, 100), title, font=title_font, fill="#174D78",
        stroke_width=5, stroke_fill="white", anchor="mt"
    )
    draw.text(
        (PAGE_W // 2, 250), subtitle, font=subtitle_font, fill="#E64F83",
        stroke_width=4, stroke_fill="white", anchor="mt"
    )

    # Small retail-style age and page-count ribbon.
    ribbon = (250, PAGE_H - 205, PAGE_W - 250, PAGE_H - 92)
    draw.rounded_rectangle(ribbon, radius=48, fill="#FFF3B8", outline="#FFFFFF", width=8)
    badge_font = get_font(48)
    draw.text(
        (PAGE_W // 2, PAGE_H - 177), "AGES 4-8  •  14 COLORING PAGES",
        font=badge_font, fill="#28536B", anchor="mt"
    )

    cover.convert("RGB").save(cover_path, "PNG")
    print("Premium colorful animal cover ready")
    return cover_path


def create_pdf(cover_path, page_paths):
    if len(page_paths) != 14:
        raise RuntimeError("The book must contain exactly 14 coloring pages")

    pdf_path = os.path.join(
        OUTPUT,
        "Amazing_Animals_Coloring_Book.pdf"
    )

    pdf = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4

    all_pages = [cover_path] + page_paths

    for path in all_pages:
        pdf.drawImage(
            ImageReader(path),
            0,
            0,
            width=width,
            height=height,
            preserveAspectRatio=False
        )
        pdf.showPage()

    pdf.save()

    print("PDF CREATED:", pdf_path)
    print("TOTAL PAGES: 15")



def write_book_metadata(page_paths):
    """Save the book's source-of-truth content for the marketing pipeline."""
    animals = []
    for (name, description), path in zip(ANIMALS, page_paths):
        animals.append({
            "name": name,
            "description": description,
            "image": os.path.relpath(path, OUTPUT).replace(os.sep, "/")
        })

    metadata = {
        "book_id": "amazing-animals",
        "title": "My Amazing Animals",
        "subtitle": "Coloring Book",
        "target_age": "4-8",
        "language": "English",
        "cover": "cover.png",
        "pdf": "Amazing_Animals_Coloring_Book.pdf",
        "total_pages": 1 + len(animals),
        "coloring_pages": len(animals),
        "animals": animals
    }

    metadata_path = os.path.join(OUTPUT, "book_metadata.json")
    with open(metadata_path, "w", encoding="utf-8") as file:
        json.dump(metadata, file, ensure_ascii=False, indent=2)

    print("BOOK METADATA SAVED:", metadata_path)
    return metadata_path

def main():
    print("Starting AutoColor Factory AI")

    cover_path = make_cover()

    page_paths = []

    for index, (name, description) in enumerate(ANIMALS, 1):
        path = make_coloring_page(name, description, index)
        page_paths.append(path)

    create_pdf(cover_path, page_paths)
    write_book_metadata(page_paths)

    print("BOOK COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
