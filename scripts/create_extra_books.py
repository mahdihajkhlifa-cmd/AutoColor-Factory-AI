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

def title_cover(art_path, output_path, title, subtitle, ribbon):
    with Image.open(art_path) as source:
        cover = ImageOps.fit(
            source.convert("RGB"), (W, H),
            method=Image.Resampling.LANCZOS
        ).convert("RGBA")

    # Elegant translucent title panel, layered over the original artwork.
    overlay = Image.new("RGBA", cover.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle(
        (52, 55, W - 52, 410), radius=62,
        fill=(255, 255, 255, 224),
        outline=(255, 255, 255, 245), width=8
    )
    cover = Image.alpha_composite(cover, overlay)
    draw = ImageDraw.Draw(cover)

    def fit(text, max_width, initial, minimum=42):
        size = initial
        while size > minimum:
            f = font(size, True)
            if draw.textbbox((0, 0), text, font=f, stroke_width=3)[2] <= max_width:
                return f
            size -= 4
        return font(minimum, True)

    title_font = fit(title, W - 180, 112)
    sub_font = fit(subtitle, W - 200, 64)
    draw.text(
        (W // 2, 105), title, font=title_font, fill="#174D78",
        stroke_width=5, stroke_fill="white", anchor="mt"
    )
    draw.text(
        (W // 2, 255), subtitle, font=sub_font, fill="#E65B83",
        stroke_width=3, stroke_fill="white", anchor="mt"
    )

    # Contrasting footer ribbon with a short book descriptor.
    draw.rounded_rectangle(
        (260, H - 210, W - 260, H - 95),
        radius=48, fill="#FFF0B8", outline="white", width=8
    )
    ribbon_font = fit(ribbon, W - 600, 48, 34)
    draw.text(
        (W // 2, H - 180), ribbon, font=ribbon_font,
        fill="#28536B", anchor="mt"
    )
    cover.convert("RGB").save(output_path, "PNG")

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
    cover_art = os.path.join(EXTRA, "story_cover_art.png")
    cover = os.path.join(EXTRA, "story_cover.png")
    if not os.path.isfile(cover_art):
        generate_art(
            "Premium portrait children's storybook cover illustration, no text. "
            "Milo, a small red fox cub with a white muzzle, white chest, dark paws "
            "and a green scarf, stands beside Pip, a tiny round yellow songbird "
            "with an orange beak and blue tail feathers. They discover a glowing "
            "blue feather on a winding forest path at golden sunset. Enchanting "
            "layered woodland, expressive characters, fireflies, flowers, old oak "
            "tree, warm cinematic storybook lighting, polished professional "
            "picture-book art. Keep the upper quarter calm and uncluttered for "
            "the title; characters clear in the middle. No words, letters, logo "
            "or watermark.",
            cover_art
        )
    title_cover(cover_art, cover, "MILO AND PIP", "A FOREST COLORING STORY", "A FRIENDSHIP ADVENTURE")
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
    # A 30-day topic rotation: one distinct educational theme and cover per day.
    topic_bank = [
        "Amazing Space", "Wonderful Oceans", "Green Forests", "Dinosaur Discoveries",
        "The Human Body", "Weather and Climate", "Amazing Insects", "Our Solar System",
        "World of Birds", "Under the Sea", "Rocks and Minerals", "Amazing Machines",
        "Life on a Farm", "Deserts and Dunes", "Mountains and Volcanoes",
        "The Water Cycle", "Our Five Senses", "Habitats Around the World",
        "Pollinators and Plants", "The Arctic and Antarctic", "Ancient Egypt",
        "Inventors and Inventions", "The Science of Light", "Space Exploration",
        "Healthy Food", "The Animal Kingdom", "Rivers and Lakes",
        "Earth and Its Layers", "Simple Machines", "Our Solar Neighbourhood"
    ]
    topic = topic_bank[date.today().toordinal() % len(topic_bank)]
    lesson_sets = {
        "Amazing Space": [
            ("The Sun", "The Sun is a star. It gives Earth light and warmth."),
            ("Our Planet", "Earth is the planet where we live. It has land, oceans and air."),
            ("The Moon", "The Moon travels around Earth. Sunlight makes it visible."),
            ("The Solar System", "Eight planets travel around the Sun. Earth is one of them."),
            ("Day and Night", "Earth spins. The side facing the Sun has day, while the other side has night."),
            ("Explore Safely", "Look at the night sky with an adult. Never look directly at the Sun.")
        ],
        "Wonderful Oceans": [
            ("Ocean Homes", "Oceans are huge bodies of salt water. Many plants and animals live there."),
            ("Coral Reefs", "Coral reefs are living habitats that shelter many sea creatures."),
            ("Sea Turtles", "Sea turtles breathe air and return to the surface for a breath."),
            ("Dolphins", "Dolphins are mammals. They breathe air through a blowhole."),
            ("Keep Water Clean", "Rubbish can harm ocean life. Put waste in the right bin."),
            ("Ocean Helpers", "People can protect oceans by reducing plastic and caring for beaches.")
        ],
        "Green Forests": [
            ("Tree Homes", "Trees give food and shelter to birds, insects and other animals."),
            ("Forest Layers", "Forests have layers, from the leafy canopy to the forest floor."),
            ("Seeds Grow", "Many trees begin as seeds. With water and light, they can grow."),
            ("Forest Animals", "Foxes, owls, deer and many other animals make homes in forests."),
            ("Why Forests Matter", "Forests help clean the air, protect soil and support life."),
            ("Be a Forest Friend", "Stay on paths, leave wildlife undisturbed and never leave litter.")
        ]
    }
    # Other daily themes use a clear, age-friendly six-part learning structure.
    focus_points = [
        ("Meet the Topic", "Discover what {topic} means and where we can find it in the world."),
        ("Important Parts", "Explore the main parts of {topic} and how they fit together."),
        ("How It Works", "Look closely at how things in {topic} work in everyday life."),
        ("Nature and People", "Learn how {topic} connects with plants, animals and people."),
        ("Amazing Details", "Notice interesting details, patterns and discoveries about {topic}."),
        ("Care and Discovery", "Keep learning about {topic} safely and think of ways to care for our world.")
    ]
    lessons = lesson_sets.get(topic)
    if lessons is None:
        lessons = [
            (heading, paragraph.format(topic=topic))
            for heading, paragraph in focus_points
        ]
    slug = topic.lower().replace(" ", "_").replace("&", "and").replace(",", "")
    day_index = date.today().toordinal() % len(topics)
    topic, lessons = topics[day_index]
    slug = topic.lower().replace(" ", "_")
    cover_art = os.path.join(EXTRA, f"edu_{slug}_cover_art.png")
    cover = os.path.join(EXTRA, f"edu_{slug}_cover.png")
    if not os.path.isfile(cover_art):
        generate_art(
            f"Premium portrait educational children's book COVER ART about {topic}, "
            "no typography. Create a beautiful polished picture-book illustration "
            "with a clear central subject and delightful small supporting details, "
            "bright harmonious colors, layered depth, warm inviting light and "
            "professional retail cover composition. Keep the upper quarter calm "
            "and uncluttered for a title; no words, letters, labels, logo or watermark.",
            cover_art
        )
    title_cover(cover_art, cover, topic.upper(), "A DAILY LEARNING ADVENTURE", "LEARN • EXPLORE • DISCOVER")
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
