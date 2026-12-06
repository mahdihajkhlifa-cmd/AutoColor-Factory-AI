import glob
import json
import os
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = os.getcwd()
OUTPUT = os.path.join(ROOT, "output")
PAGES = os.path.join(OUTPUT, "images")
ADS = os.path.join(OUTPUT, "advertisements")
ANALYSIS_PATH = os.path.join(OUTPUT, "book_analysis.json")
W, H = 1080, 1920
SECONDS_PER_SLIDE = 3

FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
]

def font(size):
    for path in FONT_PATHS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

def centered_text(draw, text, y, max_width, size, fill):
    current = size
    while current > 28:
        f = font(current)
        box = draw.textbbox((0, 0), text, font=f, stroke_width=1)
        if box[2] - box[0] <= max_width:
            break
        current -= 2
    f = font(current)
    box = draw.textbbox((0, 0), text, font=f, stroke_width=1)
    x = (W - (box[2] - box[0])) // 2
    draw.text((x, y), text, font=f, fill=fill, stroke_width=1, stroke_fill="white")

def make_frame(source_path, target_path, headline, footer):
    with Image.open(source_path) as source:
        image = ImageOps.fit(source.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)

    frame = image.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    draw.rounded_rectangle((42, 65, W - 42, 285), radius=38, fill=(255, 255, 255, 232))
    centered_text(draw, headline.upper(), 130, W - 120, 66, (23, 73, 112, 255))

    draw.rounded_rectangle((42, H - 275, W - 42, H - 65), radius=38, fill=(255, 255, 255, 235))
    centered_text(draw, footer, H - 205, W - 120, 54, (24, 91, 65, 255))

    Image.alpha_composite(frame, overlay).convert("RGB").save(target_path, "JPEG", quality=91)

def make_video(slides, destination):
    ffmpeg = os.environ.get("FFMPEG", "ffmpeg")
    subprocess.run([ffmpeg, "-version"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    with tempfile.TemporaryDirectory(prefix="autocolor_ad_") as tmp:
        listing = os.path.join(tmp, "slides.txt")
        frame_paths = []
        for i, (source, headline, footer) in enumerate(slides):
            frame_path = os.path.join(tmp, f"frame_{i:02d}.jpg")
            make_frame(source, frame_path, headline, footer)
            frame_paths.append(frame_path)

        with open(listing, "w", encoding="utf-8") as f:
            for frame_path in frame_paths:
                escaped = frame_path.replace("'", "'\\''")
                f.write(f"file '{escaped}'\\n")
                f.write(f"duration {SECONDS_PER_SLIDE}\\n")
            escaped = frame_paths[-1].replace("'", "'\\''")
            f.write(f"file '{escaped}'\\n")

        subprocess.run([
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", listing,
            "-vf", "fps=30,scale=1080:1920,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-movflags", "+faststart", "-an", destination
        ], check=True)

def main():
    if not os.path.isfile(ANALYSIS_PATH):
        raise FileNotFoundError("Missing output/book_analysis.json. Run marketing/analyze_book.py first.")

    with open(ANALYSIS_PATH, "r", encoding="utf-8") as file:
        book = json.load(file)

    cover = os.path.join(OUTPUT, book["cover"])
    animals = book["animals"]
    if not os.path.isfile(cover):
        raise FileNotFoundError(f"Missing book cover: {cover}")
    if len(animals) < 4:
        raise RuntimeError("At least four analyzed coloring pages are required for the three ads.")

    pages = []
    for animal in animals:
        path = os.path.join(OUTPUT, animal["image"])
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Missing page image for {animal['name']}: {path}")
        pages.append((animal, path))

    os.makedirs(ADS, exist_ok=True)
    title = book["title"]
    first = pages[:4]
    names = [item[0]["name"].title() for item in first]
    campaign_one = [
        (cover, title, "A fun coloring adventure"),
        (first[0][1], f"Meet the {names[0]}", "A page from inside the book"),
        (first[1][1], f"Discover the {names[1]}", "Big spaces to color"),
        (first[2][1], f"Explore the {names[2]}", "Creative fun for kids"),
        (cover, "Ready to color?", "Find the book in our shop"),
    ]
    campaign_two = [
        (first[0][1], f"Inside: {names[0]}", "Take a look at this page"),
        (first[1][1], f"Inside: {names[1]}", "Bold, clear coloring outlines"),
        (first[2][1], f"Inside: {names[2]}", "Animals in simple habitats"),
        (first[3][1], f"Inside: {names[3]}", "Choose your favorite colors"),
        (cover, title, "Find the book in our shop"),
    ]
    campaign_three = [
        (cover, "A creative activity", f"For ages {book['target_age']}"),
        (first[1][1], f"Color the {names[1]}", "Pick your favorite colors"),
        (first[3][1], f"Color the {names[3]}", "One page at a time"),
        (first[0][1], "Make it your own", "A screen-free activity"),
        (cover, "Start your adventure", "Find the book in our shop"),
    ]

    campaigns = [
        ("ad_01_book_preview.mp4", campaign_one),
        ("ad_02_inside_the_book.mp4", campaign_two),
        ("ad_03_creative_activity.mp4", campaign_three),
    ]

    for filename, slides in campaigns:
        path = os.path.join(ADS, filename)
        make_video(slides, path)
        print(f"Advertisement created: {path}")

    print("Created 3 book-specific vertical 9:16 advertisements.")

if __name__ == "__main__":
    main()
