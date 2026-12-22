"""
Asset generation script for AlphaNumeric Pattern Series Generator v4.0 icon.

Renders an anti-aliased Windows 11 Fluent cobalt-to-azure squircle monogram
('A1' + cyan glow separator + vector '∑ →' progression glyph) into:
  - assets/app_icon.png (512x512 RGBA)
  - assets/app_icon.ico (16, 24, 32, 48, 64, 128, 256px multi-resolution)
"""

import os
from typing import Tuple


def _render_with_qt(png_path: str) -> bool:
    """Render high-DPI anti-aliased 512x512 icon using PySide6 QPainter."""
    try:
        from PySide6.QtCore import QPointF, QRectF, Qt
        from PySide6.QtGui import (
            QColor,
            QFont,
            QImage,
            QLinearGradient,
            QPainter,
            QPainterPath,
            QPen,
            QRadialGradient,
        )
        from PySide6.QtWidgets import QApplication
    except Exception:
        return False

    owns_app = QApplication.instance() is None
    _app = QApplication([]) if owns_app else QApplication.instance()

    size = 512
    img = QImage(size, size, QImage.Format.Format_RGBA8888)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    # Ambient drop shadow base
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(8, 16, 36, 110))
    p.drawRoundedRect(QRectF(36, 44, size - 72, size - 72), 108, 108)

    # Outer Windows 11 cobalt-to-royal squircle inspired by original #2563EB badge
    outer_rect = QRectF(32, 28, size - 64, size - 64)
    outer_grad = QLinearGradient(outer_rect.topLeft(), outer_rect.bottomRight())
    outer_grad.setColorAt(0.0, QColor("#2E7CF6"))
    outer_grad.setColorAt(0.55, QColor("#155EEF"))
    outer_grad.setColorAt(1.0, QColor("#0B3B9E"))
    p.setBrush(outer_grad)
    p.setPen(QPen(QColor(147, 213, 255, 170), 4))
    p.drawRoundedRect(outer_rect, 104, 104)

    # Inner deep navy frosted plate inspired by original #1E40AF card
    inner_rect = QRectF(66, 62, size - 132, size - 132)
    inner_grad = QLinearGradient(inner_rect.topLeft(), inner_rect.bottomRight())
    inner_grad.setColorAt(0.0, QColor("#172B6B"))
    inner_grad.setColorAt(1.0, QColor("#0C1842"))
    p.setBrush(inner_grad)
    p.setPen(QPen(QColor(76, 194, 255, 120), 2.5))
    p.drawRoundedRect(inner_rect, 72, 72)

    # Specular highlight top-left
    glow = QRadialGradient(145, 120, 210)
    glow.setColorAt(0.0, QColor(76, 194, 255, 62))
    glow.setColorAt(1.0, QColor(76, 194, 255, 0))
    p.setBrush(glow)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(inner_rect, 72, 72)

    # Crisp 'A1' geometric centerpiece
    font_a1 = QFont("Segoe UI Variable Display", 142, QFont.Weight.Bold)
    font_a1.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 97)
    p.setFont(font_a1)
    p.setPen(QColor("#FFFFFF"))
    p.drawText(QRectF(66, 92, size - 132, 185), Qt.AlignmentFlag.AlignCenter, "A1")

    # Cyan horizon separator pill
    pill_grad = QLinearGradient(132, 286, 380, 286)
    pill_grad.setColorAt(0.0, QColor(76, 194, 255, 40))
    pill_grad.setColorAt(0.5, QColor(76, 194, 255, 235))
    pill_grad.setColorAt(1.0, QColor(76, 194, 255, 40))
    p.setBrush(pill_grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(132, 286, 248, 5), 2.5, 2.5)

    # Vector Sigma (left) + smooth Vector Progression Arrow (right)
    sigma_pen = QPen(
        QColor("#7DD3FC"),
        11,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(sigma_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    sigma = QPainterPath()
    sigma.moveTo(222, 326)
    sigma.lineTo(170, 326)
    sigma.lineTo(202, 360)
    sigma.lineTo(170, 394)
    sigma.lineTo(222, 394)
    p.drawPath(sigma)

    arrow_pen = QPen(
        QColor("#4CC2FF"),
        11,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    p.setPen(arrow_pen)
    p.drawLine(QPointF(258, 360), QPointF(336, 360))
    p.drawLine(QPointF(310, 334), QPointF(338, 360))
    p.drawLine(QPointF(310, 386), QPointF(338, 360))

    p.end()
    saved = img.save(png_path, "PNG")
    if owns_app and _app is not None:
        _app.quit()
    return bool(saved)


def _render_with_pil_supersampled(png_path: str) -> None:
    """Fallback 4x supersampled Pillow icon renderer when PySide6 GUI is unavailable."""
    from PIL import Image, ImageDraw, ImageFont

    scale = 2
    size = 256 * scale
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [32, 28, size - 32, size - 36],
        radius=104,
        fill=(21, 94, 239, 255),
        outline=(147, 213, 255, 180),
        width=4,
    )
    draw.rounded_rectangle(
        [66, 62, size - 66, size - 70],
        radius=72,
        fill=(16, 33, 86, 255),
        outline=(76, 194, 255, 130),
        width=3,
    )
    try:
        font_large = ImageFont.truetype("arialbd.ttf", 148)
    except IOError:
        font_large = ImageFont.load_default()

    draw.text((size // 2, 184), "A1", fill=(255, 255, 255, 255), anchor="mm", font=font_large)
    draw.rounded_rectangle([132, 286, 380, 291], radius=3, fill=(76, 194, 255, 220))
    # Vector sigma
    draw.line([(222, 326), (170, 326), (202, 360), (170, 394), (222, 394)], fill=(125, 211, 252, 255), width=11, joint="curve")
    # Vector arrow
    draw.line([(258, 360), (336, 360)], fill=(76, 194, 255, 255), width=11)
    draw.line([(310, 334), (338, 360), (310, 386)], fill=(76, 194, 255, 255), width=11, joint="curve")

    img.save(png_path, "PNG")


def generate_app_icon() -> Tuple[str, str]:
    from PIL import Image

    assets_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(assets_dir, exist_ok=True)

    png_path = os.path.join(assets_dir, "app_icon.png")
    ico_path = os.path.join(assets_dir, "app_icon.ico")

    if not _render_with_qt(png_path):
        _render_with_pil_supersampled(png_path)

    pil_img = Image.open(png_path).convert("RGBA")
    pil_img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated icons: {png_path}, {ico_path}")
    return png_path, ico_path


if __name__ == "__main__":
    generate_app_icon()
