import os
from PIL import Image, ImageDraw, ImageFont

def create_app_icon(size):
    # High-res canvas with anti-aliasing (supersampled 4x)
    scale = 4
    canvas_size = size * scale
    img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 1. Dark Rounded Background
    pad = int(canvas_size * 0.06)
    radius = int(canvas_size * 0.22)
    bg_box = [pad, pad, canvas_size - pad, canvas_size - pad]
    draw.rounded_rectangle(bg_box, radius=radius, fill=(9, 13, 22, 255), outline=(16, 185, 129, 255), width=int(scale * 2))

    # 2. Emerald Green Badge
    badge_pad = int(canvas_size * 0.18)
    badge_radius = int(canvas_size * 0.16)
    badge_box = [badge_pad, badge_pad, canvas_size - badge_pad, canvas_size - badge_pad]
    draw.rounded_rectangle(badge_box, radius=badge_radius, fill=(16, 185, 129, 255))

    # 3. Inner Dark Green Contrast Bubble
    in_pad = int(canvas_size * 0.24)
    in_radius = int(canvas_size * 0.12)
    in_box = [in_pad, in_pad, canvas_size - in_pad, canvas_size - in_pad]
    draw.rounded_rectangle(in_box, radius=in_radius, fill=(4, 120, 87, 255))

    # 4. White Lightning / Fast Sync Bolt
    cx = canvas_size // 2
    cy = canvas_size // 2
    bolt = [
        (cx + int(canvas_size * 0.05), cy - int(canvas_size * 0.18)),
        (cx - int(canvas_size * 0.14), cy + int(canvas_size * 0.02)),
        (cx - int(canvas_size * 0.02), cy + int(canvas_size * 0.02)),
        (cx - int(canvas_size * 0.06), cy + int(canvas_size * 0.20)),
        (cx + int(canvas_size * 0.14), cy - int(canvas_size * 0.01)),
        (cx + int(canvas_size * 0.02), cy - int(canvas_size * 0.01)),
    ]
    draw.polygon(bolt, fill=(255, 255, 255, 255))

    # 5. Signal Dot (Top Right)
    dot_r = int(canvas_size * 0.04)
    dot_cx = canvas_size - int(canvas_size * 0.24)
    dot_cy = int(canvas_size * 0.24)
    draw.ellipse([dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r], fill=(52, 211, 153, 255))

    # Resize down smoothly using LANCZOS filter
    return img.resize((size, size), Image.Resampling.LANCZOS)

def main():
    base_res = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "android-app", "android", "app", "src", "main", "res"))
    
    densities = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }

    print("Generating Student Messenger production icons...")
    for folder, size in densities.items():
        dir_path = os.path.join(base_res, folder)
        os.makedirs(dir_path, exist_ok=True)
        
        icon = create_app_icon(size)
        
        # Save standard & round launcher icons
        icon.save(os.path.join(dir_path, "ic_launcher.png"), "PNG")
        icon.save(os.path.join(dir_path, "ic_launcher_round.png"), "PNG")
        print(f" [OK] {folder}/ic_launcher.png ({size}x{size})")

    print("\nAll production icons generated successfully!")

if __name__ == "__main__":
    main()