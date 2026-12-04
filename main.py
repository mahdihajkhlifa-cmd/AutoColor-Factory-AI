
import os
import random
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors

OUTPUT = "output"
os.makedirs(OUTPUT, exist_ok=True)

W, H = A4
BOOK = os.path.join(OUTPUT, "Cute_Animals_Coloring_Book.pdf")

animals = [
    "Cute Cat", "Happy Bear", "Funny Rabbit",
    "Little Lion", "Friendly Fox", "Cute Panda",
    "Sweet Koala", "Funny Monkey", "Little Owl",
    "Happy Dog", "Cute Pig", "Baby Tiger",
    "Lovely Deer", "Little Elephant", "Happy Frog"
]

def cover(c):
    c.setFillColor(colors.HexColor("#DDF4FF"))
    c.rect(0, 0, W, H, fill=1, stroke=0)

    c.setFillColor(colors.HexColor("#1674C0"))
    c.setFont("Helvetica-Bold", 30)
    c.drawCentredString(W/2, H-115, "CUTE ANIMALS")

    c.setFillColor(colors.HexColor("#E94D8A"))
    c.setFont("Helvetica-Bold", 23)
    c.drawCentredString(W/2, H-155, "COLORING BOOK")

    c.setFillColor(colors.HexColor("#FFCC4D"))
    c.circle(W/2, H/2+20, 125, fill=1, stroke=0)

    c.setStrokeColor(colors.black)
    c.setLineWidth(4)
    c.circle(W/2, H/2+20, 90, fill=0, stroke=1)
    c.circle(W/2-32, H/2+45, 10, fill=0, stroke=1)
    c.circle(W/2+32, H/2+45, 10, fill=0, stroke=1)
    c.circle(W/2, H/2+10, 17, fill=0, stroke=1)
    c.arc(W/2-35, H/2-35, W/2+35, H/2+30, 200, 140)

    c.setFillColor(colors.HexColor("#1674C0"))
    c.setFont("Helvetica-Bold", 17)
    c.drawCentredString(W/2, 100, "15 FUN ANIMAL PAGES")

    c.setFillColor(colors.black)
    c.setFont("Helvetica", 11)
    c.drawCentredString(W/2, 75, "Printable Digital Coloring Book")

def draw_animal(c, name, index):
    cx, cy = W/2, H/2+15
    c.setStrokeColor(colors.black)
    c.setFillColor(colors.white)
    c.setLineWidth(3)

    # Body
    c.ellipse(cx-105, cy-175, cx+105, cy+5, fill=0, stroke=1)

    # Ears
    if index % 4 == 0:
        c.circle(cx-75, cy+105, 43, fill=0, stroke=1)
        c.circle(cx+75, cy+105, 43, fill=0, stroke=1)
    elif index % 4 == 1:
        c.ellipse(cx-115, cy+65, cx-40, cy+190, fill=0, stroke=1)
        c.ellipse(cx+40, cy+65, cx+115, cy+190, fill=0, stroke=1)
    elif index % 4 == 2:
        p = c.beginPath()
        p.moveTo(cx-85, cy+65)
        p.lineTo(cx-110, cy+175)
        p.lineTo(cx-25, cy+125)
        p.close()
        c.drawPath(p, fill=0, stroke=1)
        p = c.beginPath()
        p.moveTo(cx+85, cy+65)
        p.lineTo(cx+110, cy+175)
        p.lineTo(cx+25, cy+125)
        p.close()
        c.drawPath(p, fill=0, stroke=1)
    else:
        c.circle(cx-75, cy+100, 30, fill=0, stroke=1)
        c.circle(cx+75, cy+100, 30, fill=0, stroke=1)

    # Head
    c.circle(cx, cy+55, 105, fill=0, stroke=1)

    # Eyes
    c.circle(cx-38, cy+75, 9, fill=0, stroke=1)
    c.circle(cx+38, cy+75, 9, fill=0, stroke=1)

    # Muzzle and nose
    c.circle(cx, cy+25, 30, fill=0, stroke=1)
    c.circle(cx, cy+35, 7, fill=0, stroke=1)

    # Smile
    c.arc(cx-22, cy+2, cx+22, cy+35, 200, 140)

    # Decorative spots
    for x in [-65, 65]:
        c.circle(cx+x, cy-95, 8, fill=0, stroke=1)

    # Name
    c.setFont("Helvetica-Bold", 20)
    c.drawCentredString(W/2, 95, name)

    # Decorative stars
    for x, y in [(90, 570), (490, 570), (110, 260), (470, 260)]:
        c.circle(x, y, 12, fill=0, stroke=1)

def create_book():
    c = canvas.Canvas(BOOK, pagesize=A4)

    # Cover
    cover(c)
    c.showPage()

    # Coloring pages
    for i, animal in enumerate(animals):
        c.setStrokeColor(colors.black)
        c.setLineWidth(1)
        c.rect(25, 25, W-50, H-50, fill=0, stroke=1)
        draw_animal(c, animal, i)
        c.showPage()

    c.save()
    print("Book created:", BOOK)

if __name__ == "__main__":
    create_book()
