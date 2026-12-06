import json
import os
import re

OUTPUT = os.path.join("output")
METADATA_PATH = os.path.join(OUTPUT, "book_metadata.json")
ANALYSIS_PATH = os.path.join(OUTPUT, "book_analysis.json")
ADS_DIR = os.path.join(OUTPUT, "advertisements")


def slugify(value):
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value or "coloring-book"


def main():
    if not os.path.isfile(METADATA_PATH):
        raise FileNotFoundError(
            "Missing output/book_metadata.json. Generate the book first."
        )

    with open(METADATA_PATH, "r", encoding="utf-8") as file:
        metadata = json.load(file)

    required = ["title", "cover", "pdf", "animals", "target_age"]
    missing = [key for key in required if key not in metadata]
    if missing:
        raise ValueError(f"Book metadata is incomplete: {', '.join(missing)}")

    animals = metadata["animals"]
    if not isinstance(animals, list) or not animals:
        raise ValueError("Book metadata contains no coloring-page subjects.")

    checked_animals = []
    for animal in animals:
        if not isinstance(animal, dict) or not animal.get("name") or not animal.get("image"):
            raise ValueError("Every page entry needs a name and image path.")
        image_path = os.path.join(OUTPUT, animal["image"])
        if not os.path.isfile(image_path):
            raise FileNotFoundError(f"Missing page for {animal['name']}: {image_path}")
        checked_animals.append({
            "name": animal["name"],
            "description": animal.get("description", ""),
            "image": animal["image"]
        })

    cover_path = os.path.join(OUTPUT, metadata["cover"])
    if not os.path.isfile(cover_path):
        raise FileNotFoundError(f"Missing cover: {cover_path}")

    analysis = {
        "book_id": metadata.get("book_id") or slugify(metadata["title"]),
        "title": metadata["title"],
        "subtitle": metadata.get("subtitle", "Coloring Book"),
        "target_age": metadata["target_age"],
        "language": metadata.get("language", "English"),
        "cover": metadata["cover"],
        "pdf": metadata["pdf"],
        "total_pages": metadata.get("total_pages", len(checked_animals) + 1),
        "coloring_pages": len(checked_animals),
        "subjects": [animal["name"] for animal in checked_animals],
        "animals": checked_animals
    }

    os.makedirs(ADS_DIR, exist_ok=True)
    with open(ANALYSIS_PATH, "w", encoding="utf-8") as file:
        json.dump(analysis, file, ensure_ascii=False, indent=2)

    subject_list = ", ".join(analysis["subjects"])
    caption = (
        f"Discover {analysis['title']}! This children's coloring book "
        f"includes {analysis['coloring_pages']} coloring pages featuring "
        f"{subject_list}. Designed for ages {analysis['target_age']}. "
        "Choose your favorite colors and enjoy a creative activity. "
        "Find the book in our shop.\\n\\n"
        "#ColoringBook #KidsActivities #AnimalLovers #CreativeKids #ColoringPages"
    )
    with open(os.path.join(ADS_DIR, "captions.txt"), "w", encoding="utf-8") as file:
        file.write("BOOK: " + analysis["title"] + "\\n")
        file.write("SUBJECTS: " + subject_list + "\\n\\n")
        file.write("FACEBOOK / INSTAGRAM / YOUTUBE SHORTS CAPTION\\n")
        file.write(caption + "\\n")
        file.write("\\nAdd the real product URL before publishing.\\n")

    print("BOOK ANALYZED:", analysis["title"])
    print("SUBJECTS FOUND FROM GENERATION DATA:", subject_list)
    print("ANALYSIS SAVED:", ANALYSIS_PATH)
    print("CAPTIONS SAVED:", os.path.join(ADS_DIR, "captions.txt"))


if __name__ == "__main__":
    main()
