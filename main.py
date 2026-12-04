
import os
import io
import base64
import requests

from PIL import Image, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.lib import colors


# Cloudflare settings
ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN")

MODEL = "@cf/black-forest-labs/flux-1-schnell"

if not ACCOUNT_ID or not API_TOKEN:
    raise RuntimeError(
        "Missing Cloudflare account ID or API token. "
        "Check GitHub Secrets."
    )

API_URL = (
    "https://api.cloudflare.com/client/v4/accounts/"
    + ACCOUNT_ID
    + "/ai/run/"
    + MODEL
)

OUTPUT = "output"
IMAGES = os.path.join(OUTPUT, "images")

os.makedirs(IMAGES, exist_ok=True)


# Exactly 14 coloring pages
ANIMALS = [
    "cute sitting kitten",
    "happy puppy with floppy ears",
    "little rabbit holding a carrot",
    "friendly baby lion",
    "cute sitting panda",
    "smiling baby elephant",
    "happy little frog",
    "teddy bear with a bow",
    "cute baby fox",
    "friendly giraffe",
    "little penguin",
    "baby turtle",
    "cute squirrel",
    "happy little monkey"
]


def generate_image(animal, index):

    prompt = (
        "A professional children's coloring book illustration "
        "for children aged 4 to 8. "
        f"Subject: {animal}. "
        "One single cute friendly animal, centered, "
        "full body visible, large simple shapes, "
        "adorable expressive face, thick smooth black outlines, "
        "clean pure white background, "
        "simple small decorations. "
        "Pure black and white line art. "
        "No colors, no gray shading, no shadows, "
        "no gradients, no text, no letters, no watermark. "
        "Easy to color with crayons. Printable coloring page."
    )

    print(f"Generating image {index}/14: {animal}")

    try:
        response = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {API_TOKEN}",
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            json={
                "prompt": prompt,
                "steps": 4
            },
            timeout=180
        )

        # Show the real Cloudflare error
        if not response.ok:
            print("\n========== CLOUDFLARE ERROR ==========")
            print("HTTP STATUS:", response.status_code)
            print("RESPONSE:", response.text[:5000])
            print("======================================\n")

            raise RuntimeError(
                f"Cloudflare rejected image {index}. "
                f"HTTP {response.status_code}"
            )

        data = response.json()

        if not data.get("success", False):
            print("Cloudflare API errors:", data.get("errors"))
            raise RuntimeError("Cloudflare API returned success=false")

        result = data.get("result", {})
        encoded = result.get("image")

        if not encoded:
            print("Unexpected API response:", str(data)[:2000])
            raise RuntimeError("No image found in Cloudflare response")

        raw = base64.b64decode(encoded, validate=True)

        image = Image.open(io.BytesIO(raw)).convert("RGB")

        # Convert to black and white line art
        gray = ImageOps.grayscale(image)
        gray = ImageOps.autocontrast(gray)

        binary = gray.point(
            lambda pixel: 0 if pixel < 190 else 255
        )

        path = os.path.join(
            IMAGES,
            f"page_{index:02d}.png"
        )

        binary.save(path)

        print("Generated successfully:", animal)

        return path

    except requests.exceptions.RequestException as error:
        print("NETWORK ERROR:", str(error))
        raise


def create_cover(pdf):

    width, height = A4

    pdf.setFillColor(colors.HexColor("#DDF3FF"))
    pdf.rect(0, 0, width, height, fill=1, stroke=0)

    pdf.setFillColor(colors.HexColor("#1674C0"))
    pdf.setFont("Helvetica-Bold", 29)

    pdf.drawCentredString(
        width / 2,
        height - 130,
        "MY CUTE ANIMALS"
    )

    pdf.setFillColor(colors.HexColor("#E94D8A"))
    pdf.setFont("Helvetica-Bold", 24)

    pdf.drawCentredString(
        width / 2,
        height - 170,
        "COLORING BOOK"
    )

    pdf.setFillColor(colors.HexColor("#FFCC4D"))
    pdf.circle(width / 2, height / 2, 105, fill=1, stroke=0)

    pdf.setStrokeColor(colors.black)
    pdf.setLineWidth(5)

    pdf.circle(width / 2, height / 2, 75, fill=0, stroke=1)
    pdf.circle(width / 2 - 25, height / 2 + 15, 8)
    pdf.circle(width / 2 + 25, height / 2 + 15, 8)
    pdf.circle(width / 2, height / 2 - 12, 12)

    pdf.setFillColor(colors.black)
    pdf.setFont("Helvetica-Bold", 17)

    pdf.drawCentredString(
        width / 2,
        125,
        "14 FUN COLORING PAGES"
    )

    pdf.setFont("Helvetica", 12)

    pdf.drawCentredString(
        width / 2,
        95,
        "For Children Ages 4-8"
    )

    pdf.showPage()


def create_pdf(paths):

    pdf_path = os.path.join(
        OUTPUT,
        "Cute_Animals_Coloring_Book.pdf"
    )

    pdf = canvas.Canvas(pdf_path, pagesize=A4)

    width, height = A4

    # Page 1: Cover
    create_cover(pdf)

    # Pages 2-15: Coloring pages
    for path in paths:

        image = Image.open(path).convert("RGB")
        reader = ImageReader(image)

        pdf.drawImage(
            reader,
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


def main():

    print("Starting AutoColor Factory AI")

    paths = []

    for index, animal in enumerate(ANIMALS, 1):

        path = generate_image(animal, index)
        paths.append(path)

    create_pdf(paths)

    print("BOOK COMPLETED SUCCESSFULLY")
    print("Total pages: 15")


if __name__ == "__main__":
    main()
