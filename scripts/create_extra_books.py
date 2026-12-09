import os
import io
import textwrap
import requests
from datetime import date
from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader

ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN")
MODEL = "@cf/black-forest-labs/flux-1-schnell"
API_URL = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/{MODEL}"
OUT = "output"
EXTRA = os.path.join(OUT, "extra_books")
os.makedirs(EXTRA, exist_ok=True)
W, H = 1654, 2339
FONT_PATHS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"]
BOLD_PATHS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]

def font(size, bold=False):
    for p in (BOLD_PATHS if bold else FONT_PATHS):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def generate_art(prompt, path):
    if not ACCOUNT_ID or not API_TOKEN:
        raise RuntimeError("Cloudflare secrets are missing")
    r = requests.post(API_URL, headers={"Authorization": f"Bearer {API_TOKEN}", "Content-Type": "application/json"}, json={"prompt": prompt, "steps": 4}, timeout=180)
    if r.status_code == 429:
        raise RuntimeError("Cloudflare HTTP 429 rate limit. Stop and try later.")
    r.raise_for_status()
    data = r.json()
    if not data.get("success") or not data.get("result", {}).get("image"):
        raise RuntimeError(f"Cloudflare image generation failed: {data.get('errors')}")
    import base64
    raw = base64.b64decode(data["result"]["image"])
    with Image.open(io.BytesIO(raw)) as im:
        im.convert("RGB").save(path, "PNG")
    return path

def wrap_lines(draw, text, fnt, max_width):
    words, lines, line = text.split(), [], ""
    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0, 0), test, font=fnt)[2] <= max_width:
            line = test
        else:
            if line: lines.append(line)
            line = word
    if line: lines.append(line)
    return lines

def add_story_text(image, text, page_no):
    draw = ImageDraw.Draw(image)
    fnt = font(43)
    max_width = W - 220
    lines = wrap_lines(draw, text, fnt, max_width)
    line_h = 58
    block_h = len(lines) * line_h + 48
    # Vary placement by page, leaving the illustration unobstructed.
    y = 115 if page_no % 2 else H - block_h - 110
    # Clean white text area without a frame or border.
    draw.rectangle((90, y - 18, W - 90, y + block_h), fill="white")
    for i, line in enumerate(lines):
        draw.text((W // 2, y + i * line_h), line, font=fnt, fill="black", anchor="ma")
    return image

def add_educational_text(image, title, paragraph, page_no):
    draw = ImageDraw.Draw(image)
    title_font, body_font = font(72, True), font(43)
    title_lines = wrap_lines(draw, title, title_font, W - 220)
    body_lines = wrap_lines(draw, paragraph, body_font, W - 240)
    block_h = len(title_lines) * 88 + len(body_lines) * 62 + 65
    y = 100 if page_no % 2 else H - block_h - 100
    draw.rectangle((85, y - 20, W - 85, y + block_h), fill="white")
    yy = y
    for line in title_lines:
        draw.text((W // 2, yy), line, font=title_font, fill="black", anchor="ma")
        yy += 88
    yy += 12
    for line in body_lines:
        draw.text((W // 2, yy), line, font=body_font, fill="black", anchor="ma")
        yy += 62
    return image

def title_cover(path, title, subtitle):
    with Image.open(path) as im:
        cover = im.convert("RGB")
    draw = ImageDraw.Draw(cover)
    title_font, sub_font = font(100, True), font(58, True)
    draw.rectangle((55, 45, W - 55, 300), fill="white")
    draw.text((W // 2, 85), title, font=title_font, fill="black", anchor="ma")
    draw.text((W // 2, 205), subtitle, font=sub_font, fill="black", anchor="ma")
    cover.save(path, "PNG")

def save_pdf(path, cover, pages):
    pdf = canvas.Canvas(path, pagesize=A4)
    w, h = A4
    for item in [cover] + pages:
        pdf.drawImage(ImageReader(item), 0, 0, width=w, height=h)
        pdf.showPage()
    pdf.save()

def make_storybook():
    # Recurring character descriptions are repeated verbatim in every scene prompt.
    characters = "Milo is a small curious red fox cub with a white muzzle, white chest, dark paws and a green scarf. Pip is a tiny round yellow songbird with a small orange beak and blue tail feathers."
    scenes = [
        ("A New Friend", "Milo the fox cub found a tiny bird beside the forest path. The bird introduced herself as Pip."),
        ("The Missing Feather", "Pip had lost her favorite blue feather. Milo promised to help her find it before sunset."),
        ("A Trail of Clues", "They searched beneath fern leaves and beside smooth stones. A blue feather glimmered near the old oak tree."),
        ("Across the Stream", "The feather rested on the other side of a gentle stream. Milo found stepping stones so they could cross safely."),
        ("The Windy Hill", "A playful breeze carried the feather up the hill. Pip fluttered after it while Milo followed the winding path."),
        ("A Kind Helping Hand", "A wise old turtle spotted the feather caught in a low bush and carefully freed it for Pip."),
        ("Friends Together", "Pip thanked Milo and the turtle. They watched the sky turn gold and shared a happy forest picnic."),
        ("A Feather to Remember", "Pip tucked the blue feather beside her nest. She and Milo knew that helping a friend made the day special.")
    ]
    cover = os.path.join(EXTRA, "story_cover.png")
    if not os.path.isfile(cover):
        generate_art("Colorful portrait children's storybook cover, Milo a small fox cub with white muzzle and chest, dark paws and green scarf beside Pip a tiny round yellow songbird with orange beak and blue tail feathers, cheerful woodland, polished gentle picture-book illustration, leave clear top space, no text.", cover)
    title_cover(cover, "MILO AND PIP", "A FOREST COLORING STORY")
    pages = []
    for i, (title, story) in enumerate(scenes, 1):
        p = os.path.join(EXTRA, f"story_{i:02d}.png")
        raw = os.path.join(EXTRA, f"story_art_{i:02d}.png")
        if not os.path.isfile(raw):
            prompt = f"Portrait children's coloring story illustration in pure black ink line art on white paper. Recurring characters must look consistent: {characters}. Scene: {story} Show the fox and bird clearly with simple woodland environment, bold smooth outlines, large enclosed spaces, no color, no gray, no shading, no words, no letters, no panels, no frames, no border. Leave a broad clean white area near the {'top' if i % 2 else 'bottom'} for story text."
            generate_art(prompt, raw)
        with Image.open(raw) as im:
            page = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        add_story_text(page, story, i)
        page.save(p, "PNG")
        pages.append(p)
    save_pdf(os.path.join(OUT, "Milo_and_Pips_Forest_Adventure.pdf"), cover, pages)
    print("STORYBOOK PDF CREATED")

def make_educational_book():
    topics = [
        ("Amazing Space", [
            ("The Sun", "The Sun is a star. It gives Earth light and warmth."),
            ("Our Planet", "Earth is the planet where we live. It has land, oceans and air."),
            ("The Moon", "The Moon travels around Earth. We see it because sunlight shines on it."),
            ("The Solar System", "The planets travel around the Sun. Earth is one of eight planets."),
            ("Day and Night", "Earth spins. The side facing the Sun has day, while the other side has night."),
            ("Explore Safely", "Look at the night sky with an adult. Never look directly at the Sun.")
        ]),
        ("Wonderful Oceans", [
            ("Ocean Homes", "Oceans are huge bodies of salt water. Many plants and animals live there."),
            ("Coral Reefs", "Coral reefs are living habitats that shelter many sea creatures."),
            ("Sea Turtles", "Sea turtles breathe air and return to the surface to take a breath."),
            ("Dolphins", "Dolphins are mammals. They breathe air through a blowhole."),
            ("Keep Water Clean", "Rubbish can harm ocean life. Put waste in the right bin."),
            ("Ocean Helpers", "People can protect oceans by reducing plastic and caring for beaches.")
        ]),
        ("Green Forests", [
            ("Tree Homes", "Trees give food and shelter to birds, insects and other animals."),
            ("Forest Layers", "Forests have different layers, from the leafy canopy to the forest floor."),
            ("Seeds Grow", "Many trees begin as seeds. With water, air and the right conditions, they can grow."),
            ("Forest Animals", "Foxes, owls, deer and many other animals make their homes in forests."),
            ("Why Forests Matter", "Forests help clean the air, protect soil and support life."),
            ("Be a Forest Friend", "Stay on paths, leave wildlife undisturbed and never leave litter.")
        ])
    ]
    day_index = date.today().toordinal() % len(topics)
    topic, lessons = topics[day_index]
    slug = topic.lower().replace(" ", "_")
    cover = os.path.join(EXTRA, f"edu_{slug}_cover.png")
    if not os.path.isfile(cover):
        generate_art(f"Colorful portrait educational children's book cover about {topic}, friendly age-appropriate illustration, attractive bright colors, no words or lettering, leave open title space.", cover)
    title_cover(cover, topic.upper(), "A DAILY LEARNING ADVENTURE")
    pages = []
    for i, (title, paragraph) in enumerate(lessons, 1):
        p = os.path.join(EXTRA, f"edu_{slug}_{i:02d}.png")
        raw = os.path.join(EXTRA, f"edu_art_{slug}_{i:02d}.png")
        if not os.path.isfile(raw):
            prompt = f"Portrait printable children's educational book illustration about {topic}: {title}. Show a clear friendly accurate simple scene for children ages 5 to 9, bold clean black outlines, white background, coloring-book line art, no words, no letters, no labels, no border, no shading."
            generate_art(prompt, raw)
        with Image.open(raw) as im:
            page = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        add_educational_text(page, title, paragraph, i)
        page.save(p, "PNG")
        pages.append(p)
    save_pdf(os.path.join(OUT, "Daily_Educational_Book.pdf"), cover, pages)
    print("EDUCATIONAL PDF CREATED:", topic)

def main():
    make_storybook()
    make_educational_book()

if __name__ == "__main__":
    main()
