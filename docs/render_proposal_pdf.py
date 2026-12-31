#!/usr/bin/env python3
"""docs/PROPOSAL.md -> 한지·먹빛·주홍·금박 톤의 기획서 PDF.

사용:
    python3 docs/render_proposal_pdf.py
출력:
    docs/proposal.html
    ../../documents/온닮이_랭크대전_GenRank_20261231/온닮이_랭크대전_기획서_v1.pdf
"""
from __future__ import annotations

import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MD_PATH = os.path.join(ROOT, "docs", "PROPOSAL.md")
HTML_PATH = os.path.join(ROOT, "docs", "proposal.html")
PDF_DIR = os.path.abspath(os.path.join(ROOT, "..", "..", "documents", "온닮이_랭크대전_GenRank_20261231"))
PDF_PATH = os.path.join(PDF_DIR, "온닮이_랭크대전_기획서_v1.pdf")


def inline(text: str) -> str:
    t = html.escape(text, quote=False)
    t = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    # plain URLs -> links
    t = re.sub(
        r"(?<![\"=])(https?://[^\s<|]+?)(?=[\s<|]|[.,)]?(?:\s|$))",
        lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>',
        t,
    )
    return t


def parse_front_matter(text: str):
    meta = {}
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end > 0:
            for line in text[4:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"')
            text = text[end + 5 :]
    return meta, text


def md_to_html_body(md: str) -> str:
    lines = md.splitlines()
    out = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        # code fence
        if s.startswith("```"):
            lang = s[3:].strip()
            buf = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append(f'<pre class="code"><code>{html.escape(chr(10).join(buf))}</code></pre>')
            continue
        # horizontal rule
        if s == "---":
            out.append('<hr class="rule">')
            i += 1
            continue
        # headings
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            lvl = len(m.group(1))
            txt = inline(m.group(2))
            if lvl == 1:
                out.append(f'<section class="sec"><h2 class="sec-title"><span class="seal-dot"></span>{txt}</h2></section>')
            elif lvl == 2:
                out.append(f'<h3 class="sub-title">{txt}</h3>')
            elif lvl == 3:
                out.append(f'<h4 class="sub-sub">{txt}</h4>')
            else:
                out.append(f"<h5>{txt}</h5>")
            i += 1
            continue
        # table
        if s.startswith("|") and i + 1 < n and re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", lines[i + 1].strip()):
            header = [c.strip() for c in s.strip("|").split("|")]
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th = "".join(f"<th>{inline(c)}</th>" for c in header)
            trs = []
            for r in rows:
                tds = "".join(f"<td>{inline(c)}</td>" for c in r)
                trs.append(f"<tr>{tds}</tr>")
            out.append(
                f'<div class="tablewrap"><table class="tbl"><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
            )
            continue
        # blockquote
        if s.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(f'<div class="callout">{inline(" ".join(buf))}</div>')
            continue
        # ordered list
        if re.match(r"^\d+\.\s", s):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip())
                i += 1
            lis = "".join(f"<li>{inline(x)}</li>" for x in items)
            out.append(f'<ol class="ol">{lis}</ol>')
            continue
        # unordered list
        if s.startswith("- "):
            items = []
            while i < n and lines[i].strip().startswith("- "):
                items.append(lines[i].strip()[2:].strip())
                i += 1
            lis = "".join(f"<li>{inline(x)}</li>" for x in items)
            out.append(f'<ul class="ul">{lis}</ul>')
            continue
        # image
        m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", s)
        if m:
            alt, src = m.group(1), m.group(2)
            out.append(
                f'<figure class="fig"><img src="{html.escape(src)}" alt="{html.escape(alt)}">'
                f"<figcaption>{html.escape(alt)}</figcaption></figure>"
            )
            i += 1
            continue
        # paragraph
        buf = [s]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^(#{1,4}\s|```|\||>|- |\d+\.\s|---)", lines[i].strip()):
            buf.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(buf))}</p>")
    return "\n".join(out)


CSS = r"""
@page { size: A4; margin: 15mm 13mm 17mm 13mm; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  font-family: "Noto Sans CJK KR", "Noto Sans KR", sans-serif;
  color: #221b14; font-size: 9.4pt; line-height: 1.62;
  background: #efe2c4;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
a { color: #8f3a21; text-decoration: none; word-break: break-all; }
code { font-family: "Noto Sans Mono CJK KR", monospace; font-size: 8.4pt; background: rgba(176,138,62,.16); padding: 0 2px; border-radius: 2px; }

/* ---------- cover ---------- */
.cover {
  position: relative; width: 100%; height: 262mm; overflow: hidden;
  background:
    radial-gradient(circle at 12% 8%, rgba(176,138,62,.20), transparent 40%),
    radial-gradient(circle at 90% 96%, rgba(165,38,28,.16), transparent 42%),
    linear-gradient(160deg, #17120d 0%, #211911 55%, #14100c 100%);
  color: #f1e4c3; padding: 22mm 18mm 16mm 18mm;
  page-break-after: always;
}
.cover:before {
  content: ""; position: absolute; inset: 7mm; border: 1px solid rgba(201,162,74,.55);
  pointer-events: none;
}
.cover:after {
  content: ""; position: absolute; inset: 8.4mm; border: 1px solid rgba(201,162,74,.22);
}
.cover .hanji-strip {
  position: absolute; left: 0; top: 0; bottom: 0; width: 12mm;
  background: repeating-linear-gradient(90deg, rgba(201,162,74,.35) 0 1px, transparent 1px 4mm);
  opacity: .55;
}
.cover .kicker { font-family: "Noto Serif CJK KR", serif; letter-spacing: .32em; font-size: 10pt; color: #c9a24a; }
.cover .doc-type { margin-top: 4mm; font-size: 11pt; color: #e7d7b4; opacity: .9; }
.cover h1 {
  font-family: "Noto Serif CJK KR", serif; font-weight: 900;
  font-size: 58pt; letter-spacing: -.01em; margin: 30mm 0 0 0; line-height: 1.05; color: #f6ead0;
  text-shadow: 0 2px 0 rgba(0,0,0,.35);
}
.cover .en { font-family: "Noto Serif CJK KR", serif; font-size: 15pt; color: #c9a24a; letter-spacing: .14em; margin-top: 4mm; }
.cover .sub { font-family: "Noto Serif CJK KR", serif; font-size: 17pt; color: #f0e2c2; margin-top: 10mm; line-height: 1.5; }
.cover .gold-rule { width: 46mm; height: 2px; background: #c9a24a; margin: 10mm 0 8mm; }
.cover .meta { font-size: 10.5pt; line-height: 1.9; color: #dbc9a3; max-width: 104mm; }
.cover .meta b { color: #f6ead0; font-weight: 700; }
.cover .seal {
  position: absolute; right: 20mm; bottom: 22mm; width: 30mm; height: 30mm;
  border: 2.5px solid #b3261e; border-radius: 5px; color: #d9412f;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  font-family: "Noto Serif CJK KR", serif; font-weight: 900; font-size: 11pt; line-height: 1.25;
  background: rgba(179,38,30,.10); transform: rotate(-4deg);
}
.cover .charcut { position: absolute; right: 15mm; bottom: 60mm; width: 56mm; opacity: .96; }
.cover .src { position: absolute; left: 18mm; bottom: 16mm; font-size: 9pt; color: #c9a24a; letter-spacing: .06em; }

/* ---------- body ---------- */
.content { padding: 0 1mm; }
.sec { margin-top: 7mm; page-break-after: avoid; }
.sec:first-child { margin-top: 0; }
.sec-title {
  font-family: "Noto Serif CJK KR", serif; font-weight: 900; font-size: 19pt; color: #1c1712;
  margin: 0 0 3mm 0; padding: 0 0 2.2mm 0; border-bottom: 2px solid #b08a3e;
  display: flex; align-items: center; gap: 3mm;
}
.seal-dot {
  display: inline-block; width: 6.5mm; height: 6.5mm; background: #a5261c; border-radius: 1.4mm;
  box-shadow: inset 0 0 0 1.2px rgba(246,234,208,.65); flex: none;
}
.sub-title {
  font-family: "Noto Serif CJK KR", serif; font-weight: 800; font-size: 12.6pt; color: #8f1f16;
  margin: 5mm 0 2mm 0; padding-left: 2.6mm; border-left: 3px solid #b08a3e; page-break-after: avoid;
}
.sub-sub { font-size: 10.5pt; margin: 3.5mm 0 1.5mm; color: #3b2c1c; page-break-after: avoid; }
p { margin: 0 0 2.4mm; text-align: justify; word-break: keep-all; }
.ul, .ol { margin: 0 0 2.6mm 0; padding-left: 5.2mm; }
.ul li, .ol li { margin-bottom: 1.1mm; }
hr.rule { border: 0; border-top: 1px solid rgba(176,138,62,.6); margin: 5mm 0; }
.callout {
  margin: 2.8mm 0 3.4mm; padding: 3mm 4mm; background: rgba(255,248,229,.72);
  border-left: 3px solid #a5261c; border-top: 1px solid rgba(176,138,62,.45);
  border-bottom: 1px solid rgba(176,138,62,.45); border-radius: 0 2mm 2mm 0;
  font-size: 9.2pt; page-break-inside: avoid;
}
.tablewrap { margin: 2.2mm 0 3.6mm; }
table.tbl { width: 100%; border-collapse: collapse; font-size: 8.1pt; line-height: 1.45; }
table.tbl th {
  white-space: nowrap;
  background: #211911; color: #f1e4c3; font-weight: 700; text-align: left;
  padding: 1.8mm 1.8mm; border: 1px solid #211911; font-size: 8.1pt;
}
table.tbl td { padding: 1.5mm 1.8mm; border: 1px solid rgba(120,96,56,.42); vertical-align: top; word-break: keep-all; }
table.tbl tbody tr:nth-child(even) td { background: rgba(255,250,236,.6); }
table.tbl tr { page-break-inside: avoid; }
pre.code {
  background: #1c1712; color: #ecdfbf; padding: 3.4mm 4mm; border-radius: 2mm;
  border-left: 3px solid #b08a3e; font-size: 7.8pt; line-height: 1.5; white-space: pre-wrap;
  word-break: break-all; page-break-inside: avoid; margin: 2.5mm 0 3.5mm;
}
pre.code code { background: transparent; padding: 0; font-size: 7.8pt; color: inherit; }
strong { font-weight: 700; }

.fig { margin: 3mm 0 4mm; page-break-inside: avoid; text-align: center; }
.fig img { width: 100%; max-width: 150mm; border: 1px solid rgba(176,138,62,.65); border-radius: 2mm; box-shadow: 0 2mm 5mm rgba(40,28,10,.22); }
.fig figcaption { font-size: 8.3pt; color: #5c4a31; margin-top: 1.4mm; }

.footnote { margin-top: 6mm; font-size: 8.3pt; color: #5c4a31; text-align: center; border-top: 1px solid rgba(176,138,62,.5); padding-top: 3mm; }
"""


def cover_html(meta: dict) -> str:
    return f"""
<div class="cover">
  <div class="hanji-strip"></div>
  <div class="kicker">GENRANK.COM CONTEST 2027 · DEV TRACK</div>
  <div class="doc-type">{html.escape(meta.get('doc_title',''))}</div>
  <h1>온닮이<br>랭크 대전</h1>
  <div class="en">ONDARMI RANK BATTLE</div>
  <div class="gold-rule"></div>
  <div class="sub">AI 6곳의 왕좌를 걸고<br>펼쳐지는 5라운드 브랜드 승부</div>
  <div class="gold-rule"></div>
  <div class="meta">
    <b>제작</b> 존킴(Johnkim)<br>
    <b>데이터</b> GenRank.com API v2 · 측정 주 2026-12-27<br>
    <b>방법론</b> v7.3 · <b>카테고리</b> 20개 · <b>브랜드 카드</b> 300장<br>
    <b>API 호출</b> 22건 · <b>버전</b> {html.escape(meta.get('version','v1.0'))} · {html.escape(meta.get('date',''))}
  </div>
  <img class="charcut" src="../assets/chars/h001.webp" alt="">
  <div class="seal">존킴<br>Johnkim</div>
  <div class="src">출처: GenRank.com</div>
</div>
"""


def main() -> None:
    with open(MD_PATH, encoding="utf-8") as f:
        text = f.read()
    meta, body_md = parse_front_matter(text)
    body = md_to_html_body(body_md)
    doc = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(meta.get('title',''))} — {html.escape(meta.get('doc_title',''))}</title>
<style>{CSS}</style></head>
<body>
{cover_html(meta)}
<div class="content">{body}
<div class="footnote">온닮이 랭크 대전 · GenRank.com 개발·영상 공모전 2027 개발 트랙 출품 기획서 {html.escape(meta.get('version', 'v2.0'))} · 제작 존킴(Johnkim) · 데이터 출처: GenRank.com</div>
</div>
</body></html>"""
    with open(HTML_PATH, "w", encoding="utf-8") as f:
        f.write(doc)
    print("HTML:", HTML_PATH)

    if "--html-only" in sys.argv:
        return
    os.makedirs(PDF_DIR, exist_ok=True)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1240, "height": 1754})
        page.goto("file://" + HTML_PATH)
        page.wait_for_load_state("networkidle")
        page.pdf(
            path=PDF_PATH,
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template=f'<div style="font-size:7px;color:#8a7a5c;width:100%;padding:0 13mm;font-family:sans-serif;">온닮이 랭크 대전 · 기획서 {html.escape(meta.get("version", "v2.0"))} · 출처: GenRank.com</div>',
            footer_template='<div style="font-size:7px;color:#8a7a5c;width:100%;padding:0 13mm;display:flex;justify-content:space-between;font-family:sans-serif;"><span>제작 존킴(Johnkim)</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>',
            margin={"top": "15mm", "bottom": "17mm", "left": "13mm", "right": "13mm"},
        )
        browser.close()
    print("PDF:", PDF_PATH, os.path.getsize(PDF_PATH), "bytes")


if __name__ == "__main__":
    main()
