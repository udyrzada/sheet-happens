from pathlib import Path

from PIL import Image, ImageDraw


def main():
    out = Path(__file__).resolve().parents[2] / "src" / "sheet_happens" / "assets"
    out.mkdir(exist_ok=True)
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 248, 248), radius=52, fill="#1f624a")
    draw.rounded_rectangle((56, 44, 200, 218), radius=12, fill="#f3f7ec")
    for x in (80, 117, 154):
        for y in (70, 107, 144):
            draw.rounded_rectangle((x, y, x + 22, y + 22), radius=3, fill="#459074")
    draw.rectangle((115, 181, 143, 218), fill="#1f624a")
    draw.ellipse((160, 153, 239, 232), fill="#e9b95d", outline="#1f624a", width=5)
    draw.line([(178, 193), (192, 207), (221, 176)], fill="#173f31", width=9, joint="curve")
    image.save(out / "sheet-happens.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    image.save(out / "sheet-happens.png")


if __name__ == "__main__":
    main()
