import glob
import os
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = os.getcwd()
OUTPUT = os.path.join(ROOT, "output")
PAGES = os.path.join(OUTPUT, "images")
ADS = os.path.join(OUTPUT, "advertisements")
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
    centered_text(draw, headline, 130, W - 120, 66, (23, 73, 112, 255))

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
                f.write(f"file '{escaped}'\n")
                f.write(f"duration {SECONDS_PER_SLIDE}\n")
            escaped = frame_paths[-1].replace("'", "'\\''")
            f.write(f"file '{escaped}'\n")

        subprocess.run([
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", listing,
            "-vf", "fps=30,scale=1080:1920,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-movflags", "+faststart", "-an", destination
        ], check=True)

def main():
    cover = os.path.join(OUTPUT, "cover.png")
    pages = sorted(glob.glob(os.path.join(PAGES, "page_*.png")))

    if not os.path.isfile(cover):
        raise FileNotFoundError("Missing output/cover.png. Generate the book first.")
    if len(pages) < 4:
        raise RuntimeError(f"Need at least 4 coloring pages; found {len(pages)}.")

    os.makedirs(ADS, exist_ok=True)
    p1, p2, p3, p4 = pages[:4]
    campaigns = [
        ("ad_01_book_preview.mp4", [
            (cover, "MY AMAZING ANIMALS", "A fun coloring adventure"),
            (p1, "MEET THE ANIMALS", "Big pictures to color"),
            (p2, "EXPLORE THE PAGES", "Creative fun for kids"),
            (p3, "COLOR YOUR FAVORITES", "A new page to discover"),
            (cover, "READY TO COLOR?", "Find the book in our shop"),
        ]),
        ("ad_02_inside_the_book.mp4", [
            (p1, "TAKE A LOOK INSIDE", "Friendly animal coloring pages"),
            (p2, "BOLD, CLEAR OUTLINES", "Made for coloring fun"),
            (p3, "ANIMALS IN THEIR HABITATS", "Explore one page at a time"),
            (p4, "MAKE IT YOUR OWN", "Choose your favorite colors"),
            (cover, "MY AMAZING ANIMALS", "Find the book in our shop"),
        ]),
        ("ad_03_creative_activity.mp4", [
            (cover, "A CREATIVE ACTIVITY", "For little animal lovers"),
            (p2, "PICK YOUR COLORS", "Bring each animal to life"),
            (p4, "DISCOVER AND COLOR", "A fun screen-free activity"),
            (p1, "ONE BOOK, MANY ANIMALS", "Color at your own pace"),
            (cover, "START YOUR ADVENTURE", "Find the book in our shop"),
        ]),
    ]

    for filename, slides in campaigns:
        path = os.path.join(ADS, filename)
        make_video(slides, path)
        print(f"Advertisement created: {path}")

    print("Created 3 vertical 9:16 MP4 advertisements.")
    print("Add the real store URL to the platform captions before publishing.")

if __name__ == "__main__":
    main()
