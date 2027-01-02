#!/usr/bin/env python3
"""OG 공유 이미지(1200x630) 생성 — 한지·먹빛·주홍·금박.

사용: python3 scripts/make_og.py
출력: assets/og/og-cover.png
"""
import json
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "og", "og-cover.png")
SNAP = os.path.join(ROOT, "data", "genrank_snapshot.json")

SERIF = "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf"
SANS = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"

W, H = 1200, 630
INK = (28, 24, 19)
GOLD = (201, 156, 78)
GOLD_B = (228, 192, 106)
HANJI = (246, 239, 226)
CRIMSON = (166, 52, 41)


def f(path, size):
    return ImageFont.truetype(path, size)


def main():
    snap = json.load(open(SNAP, encoding="utf-8"))
    week = snap.get("week_start", "")
    n_cat = len(snap.get("categories", []))
    n_card = sum(len(c["rankings"]) for c in snap.get("categories", []))

    img = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(img)
    # 배경 그라데이션 (먹빛 + 은은한 주홍/금)
    for y in range(H):
        t = y / H
        r = int(28 + 14 * (1 - abs(t - 0.35)))
        g = int(24 + 8 * (1 - abs(t - 0.35)))
        b = int(19 + 5 * (1 - abs(t - 0.35)))
        d.line([(0, y), (W, y)], fill=(r, g, b))
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([720, -260, 1420, 420], fill=(120, 30, 22))
    gd.ellipse([-260, 420, 460, 980], fill=(64, 50, 20))
    glow = glow.filter(ImageFilter.GaussianBlur(170))
    img = Image.blend(img, Image.blend(img, glow, 0.45), 0.8)
    d = ImageDraw.Draw(img)

    # 금박 이중 테두리
    d.rectangle([26, 26, W - 26, H - 26], outline=GOLD, width=2)
    d.rectangle([36, 36, W - 36, H - 36], outline=(90, 74, 40), width=1)

    # 왼쪽 세로 한지 띠
    for x in range(0, 26, 5):
        d.line([(x, 0), (x, H)], fill=(60, 48, 24))

    # 캐릭터 (라이벌 뒤, 온닮이 앞)
    rival = Image.open(os.path.join(ROOT, "assets", "chars", "h006.webp")).convert("RGBA")
    hero = Image.open(os.path.join(ROOT, "assets", "chars", "h001.webp")).convert("RGBA")
    rival = rival.resize((262, int(262 * rival.height / rival.width)))
    # 라이벌은 어둡게
    r_dark = Image.new("RGBA", rival.size, (0, 0, 0, 0))
    r_dark.paste(rival, (0, 0))
    alpha = rival.split()[3].point(lambda a: int(a * 0.92))
    dark = Image.eval(rival.convert("RGB"), lambda v: int(v * 0.62)).convert("RGBA")
    dark.putalpha(alpha)
    img.paste(dark, (W - 262 - 92, 62), dark)
    hero = hero.resize((296, int(296 * hero.height / hero.width)))
    img.paste(hero, (W - 296 - 64, H - hero.height + 18), hero)

    # 금 원형 장식
    d.ellipse([W - 430, 76, W - 110, 396], outline=(110, 88, 44), width=2)

    # 텍스트
    x = 78
    d.text((x, 84), "GENRANK.COM CONTEST 2027 · DEV TRACK", font=f(SANS, 17), fill=GOLD)
    # 제목
    t1 = "온닮이"
    t2 = "랭크 대전"
    ft = f(SERIF, 108)
    d.text((x - 4, 122), t1, font=ft, fill=HANJI)
    w1 = d.textlength(t1, font=ft)
    d.text((x - 4 + w1 + 26, 122), t2, font=ft, fill=GOLD_B)
    w2 = d.textlength(t2, font=ft)
    d.rectangle([x - 2, 262, x + w1 + w2 + 22, 270], fill=CRIMSON)
    d.text((x, 282), "ONDARMI RANK BATTLE · v3.4 — 날씨가 뒤집는 AI 추천 판도", font=f(SERIF, 23), fill=GOLD)

    d.text((x, 338), "GenRank 판도 지수 × 실시간 날씨 — 실내·외를 뒤집는 3단계 코스", font=f(SERIF, 25), fill=HANJI)
    d.text((x, 392), f"정적 기본 코스(JS 없이도) {n_card}장 스냅샷 · Open-Meteo 실시간 날씨 · .ics · 지도 · 공유 카드", font=f(SANS, 19), fill=(214, 198, 164))

    # 출처 뱃지
    badge = "출처: GenRank.com"
    fb = f(SANS, 25)
    bw = d.textlength(badge, font=fb)
    d.rectangle([x, 468, x + bw + 40, 468 + 52], fill=CRIMSON, outline=GOLD_B)
    d.text((x + 20, 479), badge, font=fb, fill=HANJI)
    d.text((x + bw + 62, 484), f"측정 주 {week} · 방법론 v{snap.get('methodology_version','')} · 날씨 Open-Meteo", font=f(SANS, 20), fill=(196, 179, 143))

    d.text((x, 552), "제작 존킴(Johnkim) · startupinsight108-pixel.github.io/ondarmi-rank-battle", font=f(SANS, 19), fill=(150, 132, 100))

    # 붉은 인장
    seal = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    sd = ImageDraw.Draw(seal)
    sd.rounded_rectangle([4, 4, 92, 92], radius=8, outline=(210, 70, 52, 255), width=5, fill=(165, 38, 28, 60))
    sd.text((22, 22), "존킴", font=f(SERIF, 30), fill=(226, 108, 88, 255))
    seal = seal.rotate(-5, expand=False, resample=Image.BICUBIC)
    img.paste(seal, (W - 130, H - 150), seal)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    print("saved", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
