"""
Asset generation script for AlphaNumeric Pattern Series Generator icon.
"""
import os
from PIL import Image, ImageDraw, ImageFont

def generate_app_icon():
    assets_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(assets_dir, exist_ok=True)
    
    # Create high-res 256x256 image
    size = (256, 256)
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    
    # Draw rounded rectangle background (Fluent Windows 11 style blue gradient/solid)
    bg_color = (15, 108, 189) # Windows Fluent Accent
    accent_light = (37, 99, 235)
    border_color = (255, 255, 255, 60)
    
    # Rounded badge
    margin = 16
    draw.rounded_rectangle(
        [margin, margin, size[0] - margin, size[1] - margin],
        radius=52,
        fill=accent_light,
        outline=(255, 255, 255, 120),
        width=4
    )
    
    # Inner subtle card
    inner_margin = 36
    draw.rounded_rectangle(
        [inner_margin, inner_margin, size[0] - inner_margin, size[1] - inner_margin],
        radius=36,
        fill=(30, 64, 175)
    )
    
    # Draw alphanumeric glyphs and mathematical symbol
    # Try using Arial or default
    try:
        font_large = ImageFont.truetype("arial.ttf", 68)
        font_small = ImageFont.truetype("arial.ttf", 40)
    except IOError:
        font_large = ImageFont.load_default()
        font_small = ImageFont.load_default()

    # Draw "A1" at top, and "→" or "x" at bottom
    draw.text((128, 95), "A1", fill=(255, 255, 255), anchor="mm", font=font_large)
    
    # Draw mathematical arrow or formula icon
    draw.text((128, 170), "∑ ➜", fill=(147, 197, 253), anchor="mm", font=font_small)

    png_path = os.path.join(assets_dir, "app_icon.png")
    ico_path = os.path.join(assets_dir, "app_icon.ico")
    
    image.save(png_path, "PNG")
    
    # Save as multi-resolution ICO
    image.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )
    print(f"Generated icons: {png_path}, {ico_path}")

if __name__ == "__main__":
    generate_app_icon()
