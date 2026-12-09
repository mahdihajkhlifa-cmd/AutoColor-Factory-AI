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
    # Milo and Pip stay visually consistent, but the plot changes every day.
    characters = "Milo is a small curious red fox cub with a white muzzle, white chest, dark paws and a green scarf. Pip is a tiny round yellow songbird with a small orange beak and blue tail feathers."
    story_bank = [
        ("The Secret of the Star Shell", "a sunny beach and sparkling tide pools", "find a beautiful shell that glows at sunset", "the shell is hidden among many similar shells", "a little crab", "the shell reflects the colors of the evening sky", "they return it to the beach garden and watch the sunset together"),
        ("The Rainbow Garden", "a cheerful garden after the rain", "discover why the flowers have lost their bright colors", "a thick cloud hides the sunlight", "a gentle butterfly", "tiny drops of water make a rainbow in the sky", "the garden shines with color again"),
        ("The Bell on the Mountain", "a green mountain with winding paths", "deliver a little silver bell to the mountain festival", "the path divides into three confusing trails", "a friendly mountain goat", "the highest path leads to a wonderful lookout", "everyone rings the bell to begin the festival"),
        ("The Desert Map", "a warm desert with dunes and date palms", "find the old map's hidden picture", "the wind covers the map's markings with sand", "a patient desert fox", "the map shows a secret oasis shaped like a star", "they celebrate beside the cool oasis"),
        ("The Snowflake Festival", "a snowy village beneath tall pine trees", "prepare a special decoration for the winter festival", "their paper stars keep blowing away", "a cheerful rabbit", "soft snow makes a perfect place for the decorations", "the village glows with handmade stars"),
        ("The Firefly Lantern", "a quiet forest meadow at twilight", "help light the path to the woodland picnic", "the old lantern has no candle inside", "a wise hedgehog", "fireflies can make the meadow sparkle naturally", "the friends enjoy a bright and peaceful picnic"),
        ("The Cloud Castle", "a hilltop overlooking enormous fluffy clouds", "paint a picture of the cloud shapes", "the clouds keep changing before they finish", "a playful lamb", "changing shapes can inspire even more pictures", "they make a big sky gallery for their friends"),
        ("The Butterfly Parade", "a meadow filled with wildflowers", "find the missing flower crown for the parade", "the crown has been carried away by the breeze", "a busy bee", "the crown is resting safely in a patch of daisies", "the butterflies lead a joyful parade"),
        ("The Lost Treasure Chest", "a small island with palm trees", "find a wooden chest mentioned in an old seaside rhyme", "the rhyme uses picture clues instead of words", "a gentle tortoise", "the chest holds storybooks and toy treasures", "they share the treasures with the island animals"),
        ("The Music of the River", "a clear river flowing through a leafy valley", "discover where a lovely tinkling sound comes from", "the sound echoes between the river rocks", "a little otter", "water flowing over smooth stones makes the music", "they make a nature orchestra beside the river"),
        ("The Autumn Leaf Crown", "an autumn woodland in red and gold", "make a crown for the forest celebration", "they cannot find leaves in the right shapes", "a friendly squirrel", "every leaf has its own beautiful shape", "they create a colorful crown from fallen leaves"),
        ("The Lighthouse Surprise", "a rocky coast beside a tall lighthouse", "deliver a thank-you card to the lighthouse keeper", "the winding coastal path is full of little turns", "a seaside puffin", "the puffin knows a safe path along the shore", "they watch the lighthouse shine over the sea"),
        ("The Giant Pumpkin", "a vegetable patch beside a country cottage", "find out which pumpkin will be the garden's biggest", "the biggest pumpkin is hidden behind tall leaves", "a kind garden mouse", "the hidden pumpkin is round and bright orange", "they make a cheerful harvest display"),
        ("The Crystal Cave", "a magical cave with sparkling crystals", "find the source of a beautiful blue glow", "many crystals sparkle in different colors", "a calm cave salamander", "a cluster of blue crystals reflects a beam of sunlight", "they draw a picture of the sparkling cave"),
        ("The Arctic Sky", "a snowy Arctic landscape beneath the northern lights", "paint the colors dancing across the night sky", "the colors move before the picture is finished", "a curious Arctic hare", "the lights make flowing ribbons across the sky", "they remember the colors in a special painting"),
        ("The Dinosaur Footprints", "a prehistoric valley with ferns and tall trees", "follow a trail of enormous footprints", "the footprints cross a muddy patch", "a tiny friendly dinosaur", "the tracks lead to a peaceful dinosaur family", "they wave goodbye and sketch the footprints"),
        ("The Garden in the Sky", "a make-believe garden floating among soft clouds", "find a place to plant a tiny seed", "the floating garden has no soil", "a cloud bird", "a little basket of rich soil is waiting by a tree", "a new flower opens above the clouds"),
        ("The Clockwork Village", "a whimsical village filled with friendly moving toys", "help the town clock play its morning tune", "one small gear has rolled beneath a bridge", "a toy rabbit", "the gear is beside the bridge in a patch of clover", "the clock plays a happy tune for the village"),
        ("The Puddle Planet", "a neighborhood after a gentle rain shower", "find the best puddle for a reflection picture", "ripples keep changing the reflections", "a curious duckling", "still water makes a clear mirror of the sky", "they make pictures of clouds and rooftops"),
        ("The Island Birdsong", "a tropical island with bright flowers and tall palms", "discover the bird making a beautiful morning song", "many birds are singing at once", "a colorful parrot", "the song comes from a small bird in a flowering tree", "the island birds sing together"),
        ("The Magic Library", "a cozy library with tall shelves and warm light", "find a book about a faraway forest", "the book has been placed in the wrong section", "a helpful library cat", "a tiny picture clue shows the right shelf", "they read the story together"),
        ("The Windmill Hill", "a breezy hill with a wooden windmill", "bring a colorful ribbon to decorate the windmill", "the breeze keeps lifting the ribbon", "a young lamb", "the ribbon can be tied safely to the fence nearby", "the windmill turns beside the fluttering ribbon"),
        ("The Flower Fair", "a village square filled with flower stalls", "choose a flower for the fair's welcome table", "every flower is lovely in a different way", "a gentle bee", "a mixed bouquet can include many kinds of flowers", "they arrange a bright bouquet for everyone"),
        ("The River Pebble", "a winding river with smooth round stones", "find a pebble with a heart-shaped pattern", "the riverbank has hundreds of stones", "a playful otter", "one smooth pebble has a tiny heart mark", "they leave the pebble by the river as a small treasure"),
        ("The Moonlit Meadow", "a quiet meadow beneath a starry sky", "find the perfect place to watch the stars", "tall grasses hide the open view", "a sleepy owl", "a small hill gives them a clear view of the sky", "they count constellations until bedtime"),
        ("The Coral City", "a colorful underwater reef", "find a safe path through the coral garden", "the reef has many winding passages", "a friendly sea turtle", "the turtle knows a wide open passage between the coral", "they admire the reef and promise to keep it clean"),
        ("The Paper Boat Race", "a gentle stream in a village park", "make a paper boat for a friendly race", "their first boat turns sideways in the water", "a clever frog", "folding the paper evenly helps the boat float straight", "all the boats reach the little bridge together"),
        ("The Orchard Mystery", "an apple orchard on a sunny morning", "find which tree has the sweetest-smelling blossoms", "all the trees are covered in flowers", "a small robin", "the oldest tree is full of fresh blossoms", "they help gather fallen apples for a shared snack"),
        ("The Secret Treehouse", "a woodland with a tall old oak tree", "find the hidden ladder to a little treehouse", "fallen leaves cover the first step", "a squirrel", "the ladder is tucked behind a curtain of ivy", "they decorate the treehouse with drawings"),
        ("The Starlight Kite", "a wide green hill at golden hour", "fly a special star-shaped kite", "the kite needs a steady breeze", "a friendly sheepdog", "the breeze is strongest at the top of the hill", "the kite dances high above the meadow")
    ]
    day_index = date.today().toordinal() % len(story_bank)
    story_title, setting, goal, challenge, helper, discovery, ending = story_bank[day_index]
    scenes = [
        ("A New Adventure", f"Milo and Pip arrived at {setting}. They were excited to {goal}."),
        ("A Little Problem", f"They made a plan, but soon discovered that {challenge}."),
        ("A Helpful Friend", f"Just then, they met {helper}, who offered to help them think of a new idea."),
        ("Looking Carefully", f"The friends explored the place together and noticed small clues all around them."),
        ("A Bright Idea", f"Working as a team, they discovered that {discovery}."),
        ("The Happy Moment", f"They followed the clue and finally managed to {goal}."),
        ("Sharing the Joy", f"They thanked {helper} and told their new friend how they solved the puzzle."),
        ("A Memory to Keep", f"At the end of the day, {ending}. Milo and Pip were already dreaming of their next adventure.")
    ]
    slug = story_title.lower().replace(" ", "_").replace("'", "")
    cover_art = os.path.join(EXTRA, f"story_{slug}_cover_art.png")
    cover = os.path.join(EXTRA, f"story_{slug}_cover.png")
    if not os.path.isfile(cover_art):
        generate_art(
            f"Premium portrait children's storybook cover illustration, no text. "
            f"{characters} The story is titled {story_title}. Setting: {setting}. "
            f"Show Milo and Pip together discovering: {goal}. Include delightful "
            "supporting details, expressive consistent characters, rich harmonious "
            "colors, warm cinematic storybook lighting, layered depth and polished "
            "professional picture-book art. Keep the upper quarter calm for the title. "
            "No words, letters, logos or watermark.",
            cover_art
        )
    title_cover(cover_art, cover, "MILO AND PIP", story_title.upper(), "A BRAND-NEW COLORING ADVENTURE")
    pages = []
    for i, (title, story) in enumerate(scenes, 1):
        p = os.path.join(EXTRA, f"story_{slug}_{i:02d}.png")
        raw = os.path.join(EXTRA, f"story_art_{slug}_{i:02d}.png")
        if not os.path.isfile(raw):
            prompt = (
                f"Portrait children's coloring story illustration in pure black ink line art on white paper. "
                f"Recurring characters must look consistent: {characters}. "
                f"Story setting: {setting}. Chapter: {title}. Scene: {story} "
                "Show Milo and Pip clearly with scene details that match the story. "
                "Bold smooth outlines, large enclosed spaces, simple child-friendly composition. "
                "No color, no gray, no shading, no words, no letters, no panels, no frames, no border. "
                f"Leave a broad clean white area near the {'top' if i % 2 else 'bottom'} for story text."
            )
            generate_art(prompt, raw)
        with Image.open(raw) as im:
            page = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        add_story_text(page, story, i)
        page.save(p, "PNG")
        pages.append(p)
    save_pdf(os.path.join(OUT, "Milo_and_Pips_Forest_Adventure.pdf"), cover, pages)
    print("STORYBOOK PDF CREATED:", story_title)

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
    day_index = date.today().toordinal() % len(topic_bank)
    topic = topic_bank[day_index]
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
