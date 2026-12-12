import os
import io
import json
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
STORY_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
API_URL = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/{MODEL}"
STORY_API_URL = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/v1/chat/completions"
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
    if not r.ok:
        try:
            detail = r.json()
        except ValueError:
            detail = r.text[:2000]
        raise RuntimeError(f"Cloudflare HTTP {r.status_code}: {detail}")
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
    max_width = W - 220
    size = 43
    lines = []
    while size >= 30:
        fnt = font(size)
        lines = wrap_lines(draw, text, fnt, max_width)
        line_h = size + 15
        block_h = len(lines) * line_h + 36
        if len(lines) <= 6 and block_h <= 480:
            break
        size -= 2
    reserved_top = H - 600
    reserved_bottom = H - 65
    draw.rectangle((70, reserved_top, W - 70, reserved_bottom), fill="white")
    y = reserved_top + max(18, (reserved_bottom - reserved_top - block_h) // 2)
    for i, line in enumerate(lines):
        draw.text((W // 2, y + i * line_h), line, font=fnt, fill="black", anchor="ma")
    return image

def add_educational_text(image, title, page_no):
    draw = ImageDraw.Draw(image)
    title_font = font(112, True)
    while draw.textbbox((0, 0), title, font=title_font)[2] > W - 180 and title_font.size > 58:
        title_font = font(title_font.size - 4, True)
    # Keep the item name bold, solid black, and on a clean white title area.
    draw.rectangle((70, 55, W - 70, 285), fill="white")
    draw.text((W // 2, 105), title, font=title_font, fill="black", anchor="mt")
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
        (52, 55, W - 52, 470), radius=62,
        # Fully opaque panel hides any accidental lettering generated in the artwork.
        fill=(255, 255, 255, 255),
        outline=(255, 255, 255, 255), width=8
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

    if title:
        title_font = fit(title, W - 180, 112)
        draw.text(
            (W // 2, 105), title, font=title_font, fill="#174D78",
            stroke_width=5, stroke_fill="white", anchor="mt"
        )
        subtitle_y = 255
        subtitle_size = 64
    else:
        # Story covers show only the story title, never the character-brand heading.
        subtitle_y = 145
        subtitle_size = 104
    sub_font = fit(subtitle, W - 200, subtitle_size)
    draw.text(
        (W // 2, subtitle_y), subtitle, font=sub_font, fill="#E65B83",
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


def story_title_cover(art_path, output_path, title):
    with Image.open(art_path) as source:
        cover = ImageOps.fit(source.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS).convert("RGBA")
    overlay = Image.new("RGBA", cover.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle((58, 58, W - 58, 610), radius=64,
                         fill=(255, 255, 255, 246), outline=(255, 255, 255, 255), width=8)
    cover = Image.alpha_composite(cover, overlay)
    draw = ImageDraw.Draw(cover)
    draw.text((W // 2, 105), "AN ORIGINAL COLORING STORY",
              font=font(38, True), fill="#28617A", anchor="mt")
    title_font = font(112, True)
    title_lines = wrap_lines(draw, title, title_font, W - 220)
    while (len(title_lines) > 3 or len(title_lines) * (title_font.size + 24) > 390) and title_font.size > 66:
        title_font = font(title_font.size - 4, True)
        title_lines = wrap_lines(draw, title, title_font, W - 220)
    line_h = title_font.size + 24
    total_h = len(title_lines) * line_h
    y = 190 + max(0, (360 - total_h) // 2)
    for line in title_lines:
        draw.text((W // 2, y), line, font=title_font, fill="#173F63",
                  stroke_width=2, stroke_fill="white", anchor="mt")
        y += line_h
    draw.rounded_rectangle((390, H - 205, W - 390, H - 105), radius=42,
                           fill="#FFF0B8", outline="white", width=6)
    draw.text((W // 2, H - 188), "A STORY TO COLOR", font=font(42, True),
              fill="#28536B", anchor="mt")
    cover.convert("RGB").save(output_path, "PNG")

def save_pdf(path, cover, pages):
    pdf = canvas.Canvas(path, pagesize=A4)
    w, h = A4
    for item in [cover] + pages:
        pdf.drawImage(ImageReader(item), 0, 0, width=w, height=h)
        pdf.showPage()
    pdf.save()


def record_validation_manifest(book_name, pages):
    manifest_path = os.path.join(OUT, "book_validation_manifest.json")
    try:
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError):
        manifest = {}
    manifest[book_name] = [os.path.relpath(page, OUT) for page in pages]
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)



def _story_response_json(payload):
    """Extract assistant text from Cloudflare's OpenAI-compatible response."""
    if not isinstance(payload, dict):
        raise RuntimeError("Cloudflare returned an unexpected response type")

    # Chat Completions returns choices at the top level; retain older formats as fallbacks.
    result = payload.get("result", {})
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        choices = result.get("choices") if isinstance(result, dict) else []

    response = payload.get("response")
    if not response and isinstance(result, dict):
        response = result.get("response")
    if not response and isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message", {})
        if isinstance(message, dict):
            response = message.get("content")

    if isinstance(response, list):
        response = "".join(
            part.get("text", "")
            for part in response
            if isinstance(part, dict) and part.get("type") == "text"
        )

    if not isinstance(response, str) or not response.strip():
        keys = ", ".join(sorted(str(key) for key in payload.keys()))
        finish_reason = None
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            finish_reason = choices[0].get("finish_reason")
        error_info = payload.get("errors") or payload.get("error")
        details = "top-level keys: " + (keys or "none")
        if finish_reason:
            details += "; finish_reason: " + str(finish_reason)
        if error_info:
            details += "; API error: " + str(error_info)[:500]
        raise RuntimeError("Cloudflare returned no story text (" + details + ")")

    cleaned = response.strip().replace("\u201c", '"').replace("\u201d", '"')
    fence = chr(96) * 3
    if cleaned.startswith(fence):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith(fence):
            cleaned = cleaned[:-3].strip()

    start = cleaned.find("{")
    if start < 0:
        raise RuntimeError("Story model did not return a JSON object")

    # Find the matching closing brace without being confused by braces in strings.
    depth = 0
    in_string = False
    escaped = False
    end = -1
    for index in range(start, len(cleaned)):
        char = cleaned[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end < 0:
        raise RuntimeError("Story model returned incomplete JSON")

    candidate = cleaned[start:end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        # Repair only unambiguous JSON formatting errors; validate the story afterward.
        import re
        repaired = candidate.replace("\u2018", "'").replace("\u2019", "'")
        repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
        repaired = re.sub(r'([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*:)', r'\1"\2"\3', repaired)
        try:
            return json.loads(repaired)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "Story model returned malformed JSON after formatting repair "
                f"(line {exc.lineno}, column {exc.colno})"
            ) from exc

def _validate_story(story, previous_names):
    for key in ("title", "synopsis", "setting"):
        if not isinstance(story.get(key), str) or not story[key].strip():
            raise RuntimeError("Generated story is missing " + key)
    if len(story["title"]) > 70:
        raise RuntimeError("Story title is too long")
    characters = story.get("characters")
    if not isinstance(characters, list) or not 2 <= len(characters) <= 3:
        raise RuntimeError("A story must have 2 or 3 new main characters")
    names = []
    for character in characters:
        for key in ("name", "species", "appearance", "outfit", "personality"):
            if not isinstance(character.get(key), str) or not character[key].strip():
                raise RuntimeError("Character is missing " + key)
        names.append(character["name"].strip().casefold())
    if len(set(names)) != len(names) or any(name in previous_names for name in names):
        raise RuntimeError("A recent character name was reused")
    if any(name in {"milo", "pip"} for name in names):
        raise RuntimeError("The retired Milo and Pip cast must not be reused")
    scenes = story.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != 8:
        raise RuntimeError("The story must contain exactly 8 scenes")
    for index, scene in enumerate(scenes, 1):
        for key in ("heading", "text", "illustration"):
            if not isinstance(scene.get(key), str) or not scene[key].strip():
                raise RuntimeError("Scene " + str(index) + " is missing " + key)
        count = len(scene["text"].split())
        if not 12 <= count <= 38:
            raise RuntimeError("Scene caption word count must be 12 to 38")
    return story


def generate_new_story(history):
    recent = history[-30:]
    previous_names = {
        name.casefold()
        for item in recent
        for name in item.get("character_names", [])
        if isinstance(name, str)
    }
    avoid = [
        {"title": item.get("title", ""), "synopsis": item.get("synopsis", ""),
         "characters": item.get("character_names", [])}
        for item in recent
    ]
    request_data = {
        "task": "Write one entirely original English picture-book coloring story and silently proofread it before returning JSON.",
        "audience": "Children ages 4 to 8. Natural, correct, simple English, short sentences, warm and engaging.",
        "rules": [
            "Invent a fresh plot with a clear beginning, middle and satisfying ending.",
            "Invent 2 or 3 new main characters. Never use Milo or Pip and never reuse recent character names.",
            "Prefer a different species mix, setting, personalities, outfits, problem and solution from recent books.",
            "Keep every character's appearance, colors, outfit and defining features identical on all pages.",
            "Do not use a repeated find-a-clue plot or generic filler. Every scene must move the story forward.",
            "Write exactly 8 scenes with varied, natural headings, not a fixed scene-heading template.",
            "Each scene caption must be 12 to 38 words, grammatically correct, and match its illustration.",
            "Keep the story gentle and age-appropriate. Check spelling, grammar, punctuation and continuity."
        ],
        "avoid_recent_books": avoid,
        "schema": {
            "title": "Distinctive title, no more than 7 words",
            "synopsis": "One or two sentence summary",
            "setting": "Visual setting",
            "characters": [
                {"name": "Name", "species": "Species", "appearance": "Physical appearance and colors",
                 "outfit": "Clothing or accessories", "personality": "Short personality"}
            ],
            "scenes": [
                {"heading": "Scene heading", "text": "12 to 38 polished words",
                 "illustration": "Detailed visual description of the exact action"}
            ]
        },
        "format": "Return one complete, strictly valid JSON object only. Use double quotes for every key and string. No markdown fences, comments, trailing commas, or text outside the JSON. Include exactly 8 scenes."
    }

    headers = {
        "Authorization": "Bearer " + API_TOKEN,
        "Content-Type": "application/json"
    }
    last_error = None
    for attempt in range(1, 4):
        try:
            response = requests.post(
                STORY_API_URL,
                headers=headers,
                json={
                    "model": STORY_MODEL,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are an award-winning children's picture-book author and meticulous English editor. "
                                "Return exactly one valid JSON object. Use strict JSON syntax: double-quoted keys and "
                                "strings, no trailing commas, no markdown, and no commentary."
                            )
                        },
                        {"role": "user", "content": json.dumps(request_data, ensure_ascii=False)}
                    ],
                    "max_tokens": 4096,
                    "temperature": 0.65 if attempt == 1 else 0.45,
                    "top_p": 0.85,
                    "frequency_penalty": 0.35,
                    "presence_penalty": 0.25
                },
                timeout=180
            )
            if response.status_code == 429:
                raise RuntimeError("Cloudflare story model HTTP 429 rate limit. Stop and try later.")
            if response.status_code >= 500:
                last_error = RuntimeError(
                    "Cloudflare story model temporary HTTP " + str(response.status_code)
                )
                if attempt < 3:
                    import time
                    time.sleep(attempt * 3)
                    continue
                raise last_error
            if not response.ok:
                raise RuntimeError(
                    "Cloudflare story model HTTP " + str(response.status_code) +
                    ": " + response.text[:1500]
                )

            payload = response.json()
            if not payload.get("success", True):
                raise RuntimeError("Cloudflare story model failed: " + str(payload.get("errors")))
            story = _story_response_json(payload)
            return _validate_story(story, previous_names)

        except RuntimeError as exc:
            if "HTTP 429" in str(exc):
                raise
            last_error = exc
        except (requests.RequestException, ValueError) as exc:
            last_error = exc

        if attempt < 3:
            print(
                f"Story generation attempt {attempt}/3 failed: {last_error}. Retrying..."
            )
            import time
            time.sleep(attempt * 3)

    raise RuntimeError(
        "Could not generate a valid story after 3 attempts: " + str(last_error)
    )

def load_or_create_daily_story():
    history_path = os.path.join(EXTRA, "story_history.json")
    daily_path = os.path.join(EXTRA, "daily_story.json")
    try:
        with open(history_path, "r", encoding="utf-8") as handle:
            history = json.load(handle)
        if not isinstance(history, list):
            history = []
    except (FileNotFoundError, json.JSONDecodeError):
        history = []
    today = date.today().isoformat()
    try:
        with open(daily_path, "r", encoding="utf-8") as handle:
            saved = json.load(handle)
        if saved.get("date") == today:
            return saved["story"]
    except (FileNotFoundError, json.JSONDecodeError, KeyError, TypeError):
        pass
    story = generate_new_story(history)
    history.append({
        "date": today,
        "title": story["title"],
        "synopsis": story["synopsis"],
        "character_names": [item["name"] for item in story["characters"]]
    })
    history = history[-100:]
    with open(history_path, "w", encoding="utf-8") as handle:
        json.dump(history, handle, ensure_ascii=False, indent=2)
    with open(daily_path, "w", encoding="utf-8") as handle:
        json.dump({"date": today, "story": story}, handle, ensure_ascii=False, indent=2)
    return story


def make_storybook():
    story = load_or_create_daily_story()
    story_title = story["title"]
    characters = "; ".join(
        f'{item["name"]}: {item["species"]}; {item["appearance"]}; outfit: {item["outfit"]}; personality: {item["personality"]}'
        for item in story["characters"]
    )
    setting = story["setting"]
    slug = story_title.lower().replace(" ", "_").replace("'", "")
    cover_art = os.path.join(EXTRA, f"story_{slug}_cover_art.png")
    cover = os.path.join(EXTRA, f"story_{slug}_cover.png")

    if not os.path.isfile(cover_art):
        generate_art(
            f"Premium portrait children's picture-book cover illustration, no text. "
            f"Story title concept: {story_title}. Original cast: {characters}. "
            f"Setting: {setting}. Story summary: {story['synopsis']}. "
            "Show the main characters in one joyful, memorable story moment. "
            "Beautiful expressive character design, rich harmonious colors, warm cinematic "
            "storybook lighting, layered depth, polished professional retail picture-book art. "
            "Keep the upper quarter visually calm for the real title to be typeset later. "
            "No words, letters, logos, title lettering, or watermark.",
            cover_art
        )
    story_title_cover(cover_art, cover, story_title)

    pages = []
    for i, scene in enumerate(story["scenes"], 1):
        page_path = os.path.join(EXTRA, f"story_{slug}_{i:02d}.png")
        raw_path = os.path.join(EXTRA, f"story_art_{slug}_{i:02d}.png")
        if not os.path.isfile(raw_path):
            prompt = (
                "Portrait children's story coloring-book page. "
                f"Exact scene action: {scene['illustration']}. "
                f"Story context: {scene['text']}. Setting: {setting}. "
                f"All recurring characters, with identical designs on every page: {characters}. "
                "Show only the characters needed for this scene, acting naturally and clearly. "
                "The image must match the caption and story continuity exactly. "
                "Single centered illustration, polished simple vector-style composition, balanced margins. "
                "Pure black-and-white line art on a pure white background, thick bold smooth outlines, "
                "high contrast, large open enclosed spaces easy for children ages 4–8 to color. "
                "No shading, gray tones, color, gradients, generated text, letters, panels, boxes, "
                "frames, borders, or watermark. "
                "Reserve the entire bottom 25 percent as completely empty pure white space for the caption: "
                "no characters, objects, scenery, lines, or marks there. Keep the illustration in the upper 75 percent, "
                "with complete figures and no accidental cropping. Print-ready portrait coloring page."
            )
            generate_art(prompt, raw_path)
        with Image.open(raw_path) as im:
            page = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        gray = ImageOps.autocontrast(ImageOps.grayscale(page))
        page = gray.point(lambda px: 0 if px < 185 else 255, mode="1").convert("RGB")
        add_story_text(page, scene["text"], i)
        page = ImageOps.grayscale(page).point(lambda px: 0 if px < 200 else 255, mode="1").convert("RGB")
        page.save(page_path, "PNG")
        pages.append(page_path)

    pdf_name = "Daily_Story_Coloring_Book.pdf"
    save_pdf(os.path.join(OUT, pdf_name), cover, pages)
    record_validation_manifest(pdf_name, pages)
    print(f"STORYBOOK PDF CREATED: {story_title} — {len(pages)} scenes; cast: {', '.join(c['name'] for c in story['characters'])}")



def make_educational_book():
    # 100 distinct themes; each page features one named object only.
    rows = [
        "Planets|Mercury;Venus;Earth;Mars;Jupiter;Saturn;Uranus;Neptune",
        "Dinosaurs|Tyrannosaurus;Triceratops;Stegosaurus;Brachiosaurus;Ankylosaurus;Diplodocus",
        "Human Body|Brain;Heart;Lungs;Stomach;Skeleton;Muscles",
        "Ocean Life|Whale;Dolphin;Octopus;Sea Turtle;Seahorse;Jellyfish",
        "Farm Animals|Cow;Horse;Sheep;Goat;Pig;Chicken",
        "Forest Animals|Fox;Deer;Bear;Hedgehog;Wolf;Squirrel",
        "Safari Animals|Lion;Elephant;Giraffe;Zebra;Rhinoceros;Cheetah",
        "Polar Animals|Polar Bear;Arctic Fox;Penguin;Walrus;Seal;Snowy Owl",
        "Desert Life|Camel;Fennec Fox;Scorpion;Desert Tortoise;Meerkat;Lizard",
        "Pet Friends|Cat;Dog;Rabbit;Hamster;Guinea Pig;Budgie",
        "Birds of the World|Peacock;Flamingo;Toucan;Owl;Eagle;Parrot",
        "Butterflies|Monarch Butterfly;Swallowtail;Blue Morpho;Painted Lady;Glasswing",
        "Amazing Insects|Ladybug;Beetle;Dragonfly;Grasshopper;Praying Mantis;Firefly",
        "Garden Flowers|Sunflower;Rose;Tulip;Daisy;Lavender;Daffodil",
        "Fruit Basket|Apple;Banana;Orange;Strawberry;Pineapple;Watermelon",
        "Vegetable Patch|Carrot;Broccoli;Pumpkin;Tomato;Corn;Bell Pepper",
        "Trees|Oak;Pine;Palm;Willow;Baobab;Cherry Tree",
        "Mushrooms|Morel;Chanterelle;Oyster Mushroom;Puffball;Porcini",
        "Jungle Plants|Monstera;Orchid;Bromeliad;Fern;Pitcher Plant;Bamboo",
        "Seeds and Sprouts|Acorn;Bean Seed;Sunflower Seed;Coconut;Dandelion Seed;Seedling",
        "Weather|Sun;Rain Cloud;Snowflake;Lightning;Rainbow;Wind Vane",
        "Water Cycle|Evaporation;Cloud;Condensation;Raindrop;River;Ocean",
        "Volcanoes|Shield Volcano;Cinder Cone;Lava Flow;Crater;Magma Chamber",
        "Rocks and Minerals|Amethyst;Quartz;Granite;Obsidian;Geode;Fossil",
        "Mountain World|Snowy Peak;Mountain Goat;Glacier;Alpine Lake;Mountain Cabin",
        "Rivers and Lakes|River Otter;Beaver;Water Lily;Trout;Swan;Kingfisher",
        "Rainforest|Sloth;Jaguar;Toucan;Tree Frog;Howler Monkey;Orchid",
        "Caves|Stalactite;Stalagmite;Cave Bat;Cave Salamander;Underground Lake;Crystal",
        "Continents|Africa;Asia;Europe;North America;South America;Australia",
        "World Landmarks|Eiffel Tower;Pyramids;Great Wall;Taj Mahal;Colosseum;Statue of Liberty",
        "Ancient Egypt|Sphinx;Pyramid;Sarcophagus;Hieroglyph;Canopic Jar;Obelisk",
        "Castles|Drawbridge;Tower;Crown;Throne;Knight Helmet;Coat of Arms",
        "Space Exploration|Astronaut;Space Shuttle;Space Station;Moon Rover;Space Probe;Telescope",
        "Stars and Galaxies|Red Giant;Nebula;Spiral Galaxy;Constellation;Star Cluster",
        "Moon Discoveries|Full Moon;Crescent Moon;Lunar Crater;Moon Rover;Lunar Module;Moon Rock",
        "Rockets|Rocket;Booster;Space Capsule;Launch Pad;Satellite;Mission Control",
        "Airplanes|Biplane;Passenger Plane;Glider;Seaplane;Cargo Plane;Jet Engine",
        "Trains|Steam Train;Electric Train;Bullet Train;Caboose;Railway Signal;Train Station",
        "Ships and Boats|Sailboat;Ferry;Submarine;Lifeboat;Cargo Ship;Canoe",
        "Road Vehicles|Car;Bus;Taxi;Motorcycle;Bicycle;Scooter",
        "Construction Machines|Excavator;Bulldozer;Crane;Dump Truck;Road Roller;Concrete Mixer",
        "Emergency Vehicles|Fire Engine;Ambulance;Police Car;Rescue Helicopter;Fire Boat",
        "Musical Instruments|Piano;Guitar;Violin;Drum;Trumpet;Flute",
        "Sports Equipment|Football;Basketball;Tennis Racket;Skateboard;Hockey Stick;Baseball Glove",
        "Olympic Sports|Swimming;Gymnastics;Cycling;Archery;Fencing;Athletics",
        "Jobs and Professions|Teacher;Doctor;Chef;Builder;Farmer;Pilot",
        "Tools|Hammer;Screwdriver;Wrench;Pliers;Saw;Tape Measure",
        "Kitchen Tools|Whisk;Rolling Pin;Spatula;Colander;Ladle;Measuring Cup",
        "School Supplies|Pencil;Eraser;Ruler;Backpack;Crayons;Scissors",
        "Clothing|T-Shirt;Jacket;Boots;Hat;Scarf;Gloves",
        "Furniture|Chair;Table;Sofa;Bed;Bookshelf;Lamp",
        "Rooms at Home|Kitchen;Bedroom;Bathroom;Living Room;Dining Room;Garden Shed",
        "Healthy Food|Milk;Egg;Bread;Yogurt;Cheese;Oatmeal",
        "Five Senses|Eye;Ear;Nose;Tongue;Hand",
        "Teeth and Smiles|Incisor;Canine;Molar;Toothbrush;Toothpaste;Dental Floss",
        "Bones and Skeleton|Skull;Rib Cage;Spine;Femur;Hand Bones;Foot Bones",
        "The Heart|Heart;Artery;Vein;Blood Cell;Pulse;Stethoscope",
        "The Brain|Brain;Neuron;Cerebellum;Memory;Nervous System",
        "Simple Machines|Lever;Pulley;Wheel and Axle;Inclined Plane;Wedge;Screw",
        "Magnets|Bar Magnet;Horseshoe Magnet;Compass;Magnetic Field;Iron Filings",
        "Light and Colors|Prism;Rainbow;Mirror;Shadow;Magnifying Glass;Kaleidoscope",
        "Sound and Music|Sound Wave;Bell;Echo;Tuning Fork;Speaker;Ear",
        "Electricity|Battery;Light Bulb;Plug;Switch;Circuit;Solar Panel",
        "Robots|Robot Dog;Robot Arm;Wheeled Robot;Humanoid Robot;Robot Vacuum;Rover",
        "Inventions|Telephone;Light Bulb;Printing Press;Airplane;Camera;Radio",
        "Computers|Keyboard;Mouse;Monitor;Laptop;Tablet;Printer",
        "Communication|Letter;Postcard;Telephone;Walkie-Talkie;Email;Satellite Dish",
        "Recycling|Paper Bin;Glass Bottle;Plastic Bottle;Can;Compost;Recycling Truck",
        "Protecting Nature|Reusable Bag;Bird Feeder;Tree Planting;Clean River;Wildlife Sign;Bicycle",
        "Ancient Creatures|Mammoth;Saber-Toothed Cat;Trilobite;Pterosaur;Ammonite;Giant Ground Sloth",
        "Fossils|Ammonite Fossil;Fern Fossil;Fish Fossil;Dinosaur Footprint;Trilobite Fossil;Petrified Wood",
        "Coral Reef|Clownfish;Coral;Sea Anemone;Manta Ray;Clam;Moray Eel",
        "Sharks and Rays|Great White Shark;Hammerhead Shark;Whale Shark;Stingray;Manta Ray;Sawfish",
        "Seashore Treasures|Scallop;Conch;Sand Dollar;Hermit Crab;Starfish;Sea Urchin",
        "Pond Life|Frog;Dragonfly;Tadpole;Duck;Water Lily;Pond Snail",
        "Animal Tracks|Bear Track;Fox Track;Deer Track;Bird Footprint;Rabbit Track;Dinosaur Track",
        "Animal Homes|Bird Nest;Beehive;Anthill;Beaver Lodge;Rabbit Burrow;Spider Web",
        "Animal Babies|Calf;Foal;Lamb;Cub;Kitten;Chick",
        "Nocturnal Animals|Owl;Bat;Raccoon;Hedgehog;Moth;Possum",
        "Arctic and Antarctic|Emperor Penguin;Arctic Hare;Narwhal;Musk Ox;Leopard Seal;Snowy Petrel",
        "African Wildlife|Gorilla;Hippopotamus;Hyena;Ostrich;Warthog;Gazelle",
        "Australian Wildlife|Koala;Kangaroo;Wombat;Platypus;Emu;Kookaburra",
        "Asian Wildlife|Panda;Tiger;Orangutan;Komodo Dragon;Yak;Peacock",
        "European Wildlife|Red Deer;Badger;Hedgehog;Lynx;Wild Boar;Red Squirrel",
        "Reptiles|Chameleon;Iguana;Gecko;Crocodile;Python;Tortoise",
        "Amphibians|Tree Frog;Salamander;Newt;Toad;Axolotl;Caecilian",
        "Spiders and Webs|Garden Spider;Tarantula;Jumping Spider;Orb Web;Spiderling;Water Spider",
        "Bees and Pollination|Honeybee;Bumblebee;Beehive;Pollen Basket;Flower;Honeycomb",
        "Butterfly Life Cycle|Egg;Caterpillar;Chrysalis;Butterfly;Milkweed;Cocoon",
        "Farm Crops|Wheat;Rice;Corn;Sunflower;Cotton;Soybean",
        "Farm Tools|Tractor;Plow;Wheelbarrow;Pitchfork;Watering Can;Scarecrow",
        "World Foods|Sushi;Taco;Pasta;Couscous;Dumpling;Pizza",
        "Breads and Baking|Baguette;Pretzel;Croissant;Flatbread;Muffin;Loaf",
        "Celebrations|Birthday Cake;Gift;Lantern;Party Hat;Firework;Greeting Card",
        "Seasons|Spring Flower;Summer Sun;Autumn Leaf;Winter Snowman;Rain Boots;Sled",
        "Road Safety|Traffic Light;Stop Sign;Crosswalk;Bicycle Helmet;Seat Belt;Road Sign",
        "Camping|Tent;Sleeping Bag;Campfire;Backpack;Compass;Camping Lantern",
        "Gardening|Trowel;Flower Pot;Watering Can;Garden Gloves;Rake;Seed Packet",
        "Time and Clocks|Clock;Hourglass;Calendar;Sundial;Watch;Stopwatch",
        "Underwater Explorers|Diving Mask;Flippers;Air Tank;Submarine;Underwater Camera;Research Boat"
    ]
    # Official ten-series catalogue. Each series contains rotating subtopics;
    # the same interior page template is used for every series.
    rows.extend([
        "Unicorns and Dragons|Unicorn;Friendly Dragon;Baby Dragon;Pegasus;Fairy Horse;Dragon Egg",
        "Magical Forest|Enchanted Tree;Mushroom House;Magic Wand;Fairy Door;Moonlit Pond;Glowing Crystal",
        "Mythical Creatures|Unicorn;Pegasus;Phoenix;Griffin;Friendly Dragon;Sea Serpent",
        "Mermaid Kingdom|Mermaid;Mermaid Palace;Seahorse;Sea Crown;Pearl Shell;Dolphin Friend",
        "Underwater Friends|Mermaid;Sea Turtle;Octopus;Clownfish;Jellyfish;Seahorse",
        "Princesses and Fairies|Princess;Fairy;Royal Crown;Magic Wand;Fairy Garden;Glass Slipper",
        "Royal Kingdom|Princess Castle;Royal Carriage;Throne;Crown;Royal Garden;Ballroom"
    ])
    topic_bank = {}
    for row in rows:
        topic, values = row.split("|", 1)
        topic_bank[topic] = [v.strip() for v in values.split(";") if v.strip()]

    series = [
        ("Cute Animals", ["Pet Friends", "Forest Animals", "Safari Animals", "Farm Animals", "Polar Animals", "Desert Life", "Birds of the World", "Amazing Insects", "Animal Babies", "Nocturnal Animals", "Australian Wildlife", "Asian Wildlife"]),
        ("Dinosaurs", ["Dinosaurs", "Ancient Creatures", "Fossils", "Animal Tracks"]),
        ("Cars and Vehicles", ["Road Vehicles", "Construction Machines", "Emergency Vehicles", "Airplanes", "Trains", "Ships and Boats", "Rockets"]),
        ("Unicorns and Magical Creatures", ["Unicorns and Dragons", "Magical Forest", "Mythical Creatures"]),
        ("Mermaids", ["Mermaid Kingdom", "Underwater Friends", "Underwater Explorers"]),
        ("Ocean Animals", ["Ocean Life", "Coral Reef", "Sharks and Rays", "Seashore Treasures", "Pond Life"]),
        ("Princesses and Fairies", ["Princesses and Fairies", "Royal Kingdom", "Castles"]),
        ("Space and Planets", ["Planets", "Space Exploration", "Stars and Galaxies", "Moon Discoveries", "Rockets"]),
        ("Farm Animals", ["Farm Animals", "Farm Crops", "Farm Tools"]),
        ("Butterflies and Flowers", ["Butterflies", "Garden Flowers", "Bees and Pollination", "Butterfly Life Cycle", "Gardening"])
    ]
    day_index = date.today().toordinal()
    series_name, topic_options = series[day_index % len(series)]
    topic_name = topic_options[(day_index // len(series)) % len(topic_options)]
    topic = topic_name
    items = topic_bank[topic_name]
    slug = topic.lower().replace(" ", "_").replace("&", "and").replace(",", "").replace("'", "")
    cover_art = os.path.join(EXTRA, f"edu_{slug}_cover_art.png")
    cover = os.path.join(EXTRA, f"edu_{slug}_cover.png")
    if not os.path.isfile(cover_art):
        generate_art(
            f"Premium portrait children's educational coloring book cover for the {series_name} series, featuring {topic}. "
            "Make this theme unmistakable with a polished, joyful, age-appropriate "
            "illustration, rich harmonious colors, layered composition and professional "
            "retail design. No words, letters, labels, logos or watermark."
            , cover_art
        )
    title_cover(cover_art, cover, series_name.upper(), topic, "LEARN • COLOR • DISCOVER")

    pages = []
    for i, item in enumerate(items, 1):
        p = os.path.join(EXTRA, f"edu_{slug}_{i:02d}.png")
        raw = os.path.join(EXTRA, f"edu_art_{slug}_{i:02d}.png")
        if not os.path.isfile(raw):
            prompt = (
                f"Create one page belonging to a professionally consistent collection of children's coloring book pages. "
                f"Book theme: {topic}. Page subject: {item}. "
                f"Show exactly ONE large, friendly, instantly recognizable {item} as the single centered illustration. "
                "Use a simple, clean, minimal vector-style composition with balanced full-page margins. "
                "Pure black-and-white line art only on a pure white background: thick, bold, smooth, clean black outlines, "
                "high contrast, no shading, no gray tones, no color, and no filled color areas. "
                "Keep shapes clear and include large open spaces that are easy for children ages 4 to 8 to color. "
                "Leave the upper title area clean, empty, and completely white so the item's name can be printed there later. "
                "The subject must match the book theme and fill the page attractively without being cropped. "
                "No generated text, letters, numbers, labels, captions, extra subjects, extra main objects, "
                "decorative clutter, background scenery, panels, boxes, frames, borders, shadows, gradients, or watermark. "
                "Print-ready portrait coloring page, crisp high-resolution line art, suitable for 300-DPI printing."
            )
            generate_art(prompt, raw)
        with Image.open(raw) as im:
            page = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        # Force educational interiors to pure black-and-white line art too.
        gray = ImageOps.autocontrast(ImageOps.grayscale(page))
        page = gray.point(lambda px: 0 if px < 185 else 255, mode="1").convert("RGB")
        add_educational_text(page, item.upper(), i)
        # Re-binarize after adding the title to keep the whole page strictly black and white.
        page = ImageOps.grayscale(page).point(lambda px: 0 if px < 200 else 255, mode="1").convert("RGB")
        page.save(p, "PNG")
        pages.append(p)

    save_pdf(os.path.join(OUT, "Daily_Educational_Book.pdf"), cover, pages)
    record_validation_manifest("Daily_Educational_Book.pdf", pages)
    metadata_path = os.path.join(EXTRA, "educational_book_metadata.json")
    with open(metadata_path, "w", encoding="utf-8") as handle:
        json.dump({
            "date": date.today().isoformat(),
            "series": series_name,
            "topic": topic,
            "items": items,
            "interior_style": "one centered black-and-white line-art subject per page; solid black title above"
        }, handle, ensure_ascii=False, indent=2)
    print(f"EDUCATIONAL PDF CREATED: series={series_name}; topic={topic} ({len(pages)} single-object pages)")

def main():
    make_storybook()
    make_educational_book()

if __name__ == "__main__":
    main()
