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
    fnt = font(43)
    max_width = W - 220
    lines = wrap_lines(draw, text, fnt, max_width)
    line_h = 58
    block_h = len(lines) * line_h + 48

    # Reserve a clean white caption area across the bottom of every story page.
    # This removes any generated illustration marks behind the story text.
    reserved_top = H - 600
    reserved_bottom = H - 65
    draw.rectangle((70, reserved_top, W - 70, reserved_bottom), fill="white")
    y = reserved_top + max(20, (reserved_bottom - reserved_top - block_h) // 2)

    # Place the caption directly on white paper, with no box, panel, or border.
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
    title_cover(cover_art, cover, "", story_title.upper(), "A BRAND-NEW COLORING ADVENTURE")
    pages = []
    for i, (title, story) in enumerate(scenes, 1):
        p = os.path.join(EXTRA, f"story_{slug}_{i:02d}.png")
        raw = os.path.join(EXTRA, f"story_art_{slug}_{i:02d}.png")
        if not os.path.isfile(raw):
            prompt = (
                f"Portrait children's story coloring-book page, subject: Milo and Pip in this story scene. "
                f"Scene: {story}. Setting: {setting}. Chapter: {title}. "
                f"Recurring character designs must remain identical on every page: {characters}. "
                "Single centered illustration, simple clean minimal vector-style composition, full-page balanced margins. "
                "Pure black-and-white line art only on a pure white background, thick bold smooth black outlines, high contrast, "
                "large open enclosed spaces that are easy for children ages 4-8 to color. "
                "No shading, no gray tones, no color, no color fill, no gradients, no generated text, no letters, "
                "no panels, no boxes, no frames, no borders, no watermark. "
                "Reserve the entire bottom 25 percent of the page as completely empty pure white space for a short story caption "
                "to be added later: absolutely no characters, objects, scenery, lines, marks or shading in that area. "
                "Keep the complete illustration centered in the upper 75 percent, with nothing cropped. "
                "Crisp high-resolution print-ready portrait coloring page, suitable for 300-DPI printing."
            )
            generate_art(prompt, raw)
        with Image.open(raw) as im:
            page = ImageOps.fit(im.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
        # Force every story interior to clean black-and-white printable line art,
        # even if the image model accidentally adds colored fills.
        gray = ImageOps.autocontrast(ImageOps.grayscale(page))
        page = gray.point(lambda px: 0 if px < 185 else 255, mode="1").convert("RGB")
        add_story_text(page, story, i)
        # Re-binarize after adding the caption so anti-aliased font edges
        # cannot introduce gray pixels into strict two-tone interior pages.
        page = ImageOps.grayscale(page).point(lambda px: 0 if px < 200 else 255, mode="1").convert("RGB")
        page.save(p, "PNG")
        pages.append(p)
    save_pdf(os.path.join(OUT, "Milo_and_Pips_Forest_Adventure.pdf"), cover, pages)
    record_validation_manifest("Milo_and_Pips_Forest_Adventure.pdf", pages)
    print("STORYBOOK PDF CREATED:", story_title)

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
    topic_bank = []
    for row in rows:
        topic, values = row.split("|", 1)
        topic_bank.append((topic, [v.strip() for v in values.split(";") if v.strip()]))

    topic, items = topic_bank[date.today().toordinal() % len(topic_bank)]
    slug = topic.lower().replace(" ", "_").replace("&", "and").replace(",", "").replace("'", "")
    cover_art = os.path.join(EXTRA, f"edu_{slug}_cover_art.png")
    cover = os.path.join(EXTRA, f"edu_{slug}_cover.png")
    if not os.path.isfile(cover_art):
        generate_art(
            f"Premium portrait children's educational coloring book cover about {topic}. "
            "Make this theme unmistakable with a polished, joyful, age-appropriate "
            "illustration, rich harmonious colors, layered composition and professional "
            "retail design. No words, letters, labels, logos or watermark."
            , cover_art
        )
    title_cover(cover_art, cover, topic.upper(), "A COLORING DISCOVERY BOOK", "LEARN • COLOR • DISCOVER")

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
    print(f"EDUCATIONAL PDF CREATED: {topic} ({len(pages)} single-object pages)")

def main():
    make_storybook()
    make_educational_book()

if __name__ == "__main__":
    main()
