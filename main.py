
import os
import io
import base64
import requests

from PIL import Image, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.lib import colors


ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN")

MODEL = "@cf/black-forest-labs/flux-1-schnell"

if not ACCOUNT_ID or not API_TOKEN:
    raise RuntimeError("Missing Cloudflare credentials in GitHub Secrets")

API_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{ACCOUNT_ID}/ai/run/{MODEL}"
)

OUTPUT = "output"
IMAGES = os.path.join(OUTPUT, "images")

os.makedirs(IMAGES, exist_ok=True)

ANIMALS = [
    "cute kitten sitting",
    "happy puppy",
    "little rabbit",
    "friendly baby lion",
    "cute panda",
    "smiling elephant",
    "happy frog",
    "cute teddy bear",
    "baby fox",
    "friendly giraffe",
    "little penguin",
    "cute turtle",
    "little squirrel",
    "happy monkey"
]


def make_prompt(animal, simple=False):
    if simple:
        return (
            "A simple friendly cartoon animal, "
            "black and white line drawing, "
            "thick black outlines, white background, "
            "children coloring page."
        )

    return (
        f"A cute friendly cartoon illustration of {animal}. "
        "Full body visible, centered composition, "
        "large simple shapes, adorable expression, "
        "thick smooth black outlines, "
        "pure white background, "
        "black and white coloring book line art, "
        "no gray shading, no shadows, no text."
    )


def generate_image(animal, index):

    image_path = os.path.join(
        IMAGES, f"page_{index:02d}.png"
    )

    # Reuse images already generated successfully
    if os.path.exists(image_path):
        try:
            with Image.open(image_path) as existing:
                existing.verify()
            print("Reusing image:", image_path)
            return image_path
        except Exception:
            os.remove(image_path)

    prompts = [
        make_prompt(animal),
        make_prompt(animal, simple=True)
    ]

    for attempt, prompt in enumerate(prompts, 1):

        print(
            f"Generating {index}/14: {animal} "
            f"(attempt {attempt})"
        )

        try:
            response = requests.post(
                API_URL,
                headers={
                    "Authorization": f"Bearer {API_TOKEN}",
                    "Content-Type": "application/json"
                },
                json={
                    "prompt": prompt,
                    "steps": 4
                },
                timeout=180
            )

            if not response.ok:
                print("Cloudflare status:", response.status_code)
                print("Cloudflare response:", response.text[:3000])

                # Retry only if the request was rejected
                if response.status_code == 400 and attempt == 1:
                    continue

                response.raise_for_status()

            data = response.json()

            if not data.get("success"):
                print("API errors:", data.get("errors"))
                continue

            encoded = data.get("result", {}).get("image")

            if not encoded:
                print("No image returned by API")
                continue

            raw = base64.b64decode(encoded, validate=True)

            with Image.open(io.BytesIO(raw)) as source:
                image = source.convert("RGB")

            gray = ImageOps.grayscale(image)
            gray = ImageOps.autocontrast(gray)

            # Clean black and white output
            binary = gray.point(
                lambda pixel: 0 if pixel < 190 else 255
            )

            binary.save(image_path, format="PNG")

            print("Generated successfully:", animal)

            return image_path

        except requests.exceptions.RequestException as error:
            print("Network/API error:", str(error))

            if attempt == 2:
                raise

    raise RuntimeError(
        f"Failed to generate image {index}: {animal}"
    )


def create_cover(pdf):

    width, height = A4

    pdf.setFillColor(colors.HexColor("#DDF3FF"))
    pdf.rect(0, 0, width, height, fill=1, stroke=0)

    pdf.setFillColor(colors.HexColor("#1674C0"))
    pdf.setFont("Helvetica-Bold", 28)

    pdf.drawCentredString(
        width / 2, height - 130, "MY CUTE ANIMALS"
    )

    pdf.setFillColor(colors.HexColor("#E94D8A"))
    pdf.setFont("Helvetica-Bold", 23)

    pdf.drawCentredString(
        width / 2, height - 170, "COLORING BOOK"
    )

    pdf.setFillColor(colors.HexColor("#FFCC4D"))
    pdf.circle(width / 2, height / 2, 100, fill=1, stroke=0)

    pdf.setStrokeColor(colors.black)
    pdf.setLineWidth(5)

    pdf.circle(width / 2, height / 2, 65, fill=0, stroke=1)
    pdf.circle(width / 2 - 22, height / 2 + 12, 7)
    pdf.circle(width / 2 + 22, height / 2 + 12, 7)
    pdf.circle(width / 2, height / 2 - 12, 10)

    pdf.setFillColor(colors.black)
    pdf.setFont("Helvetica-Bold", 17)

    pdf.drawCentredString(
        width / 2, 120, "14 FUN COLORING PAGES"
    )

    pdf.setFont("Helvetica", 12)

    pdf.drawCentredString(
        width / 2, 90, "For Children Ages 4-8"
    )

    pdf.showPage()


def create_pdf(paths):

    if len(paths) != 14:
        raise RuntimeError(
            f"Expected 14 images, received {len(paths)}"
        )

    pdf_path = os.path.join(
        OUTPUT, "Cute_Animals_Coloring_Book.pdf"
    )

    pdf = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4

    create_cover(pdf)

    for path in paths:

        with Image.open(path) as source:
            image = source.convert("RGB")

        pdf.drawImage(
            ImageReader(image),
            30,
            40,
            width=width - 60,
            height=height - 80,
            preserveAspectRatio=True,
            anchor="c"
        )

        pdf.showPage()

    pdf.save()

    print("PDF CREATED:", pdf_path)
    print("TOTAL PAGES: 15")


def main():

    print("Starting AutoColor Factory AI")

    paths = []

    for index, animal in enumerate(ANIMALS, 1):
        path = generate_image(animal, index)
        paths.append(path)

    create_pdf(paths)

    print("BOOK COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
