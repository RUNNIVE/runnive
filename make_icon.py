# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""아이콘을 여러 크기가 담긴 .ico로 만들고, 작은 크기에서 살아남는지 확인한다.

    python make_icon.py                    현재 assets/ornel.ico 를 크기별로 미리보기
    python make_icon.py 새그림.png          그 그림으로 assets/ornel.ico 를 다시 만든다

**왜 여러 크기를 한 파일에 담나**: Windows가 상황마다 다른 크기를 꺼내 쓴다(작업표시줄 16~24,
바탕화면 48, 큰 아이콘 보기 256). 256 한 장만 넣으면 Windows가 알아서 줄이는데, 그 축소는
품질이 나빠서 작은 크기에서 뭉개진다. 미리 각 크기로 만들어 넣어야 깨끗하다.

**16px가 관문이다.** 작업표시줄에서 실제로 보이는 크기가 그것이고, 거기서 형태가 안 남으면
아이콘으로서 실패다. 그래서 이 스크립트는 만들기만 하지 않고 **작은 크기를 확대해 보여준다** -
눈으로 확인하지 않으면 알 수 없다.

**현재 원본은 `assets/ornel.png`(1024x1024)다.** 아이콘을 바꾸려면 새 그림을 이 스크립트에
넘겨서 .ico를 다시 만든다. 같은 폴더의 `ornel.svg`는 이전 디자인이며 지금 아이콘과 무관하다
- svg를 고쳐도 아무 데도 반영되지 않는다.

(예전에는 이 스크립트가 도형을 직접 그렸다. 이모지를 아이콘으로 쓰면 그림 저작권을 침해하므로
직접 그렸던 것인데, 제대로 된 디자인이 생겨 그 역할은 끝났다.)
"""
import os
import sys

from PIL import Image

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
ICO = os.path.join(ASSETS, "ornel.ico")
SIZES = [16, 24, 32, 48, 64, 128, 256]


def build(src_path):
    """PNG 등 그림 한 장에서 여러 크기가 담긴 .ico를 만든다."""
    src = Image.open(src_path).convert("RGBA")
    if src.width != src.height:
        print(f"경고: 정사각형이 아닙니다({src.width}x{src.height}). 찌그러질 수 있습니다.")
    imgs = [src.resize((s, s), Image.LANCZOS) for s in SIZES]
    imgs[-1].save(ICO, format="ICO", sizes=[(s, s) for s in SIZES],
                  append_images=imgs[:-1])
    print(f"만들었습니다: {ICO}  ({', '.join(f'{s}px' for s in SIZES)})")


def preview(out_path):
    """실제 크기 한 줄 + 작은 크기 확대 한 줄. 16px에서 뭉개지는지 눈으로 본다."""
    row = [16, 24, 32, 48, 64, 128]
    canvas = Image.new("RGBA", (sum(row) + len(row) * 14 + 14, 230), (250, 250, 252, 255))
    x = 14
    for s in row:
        im = Image.open(ICO)
        im.size = (s, s)      # .ico 안에 실제로 들어 있는 그 크기를 꺼낸다
        im.load()
        canvas.paste(im, (x, 20), im)
        x += s + 14
    x = 14
    for s in (16, 24, 32):
        im = Image.open(ICO)
        im.size = (s, s)
        im.load()
        canvas.paste(im.resize((96, 96), Image.NEAREST), (x, 110))   # 픽셀 그대로 확대
        canvas.paste((250, 250, 252, 255), (x, 110, x + 96, 206))
        zoom = im.resize((96, 96), Image.NEAREST)
        canvas.paste(zoom, (x, 110), zoom)
        x += 110
    canvas.save(out_path)
    print(f"미리보기: {out_path}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        build(sys.argv[1])
    if not os.path.exists(ICO):
        sys.exit(f"아이콘이 없습니다: {ICO}")
    preview(os.path.join(ASSETS, "_icon_preview.png"))
