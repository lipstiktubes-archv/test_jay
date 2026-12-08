# -*- coding: utf-8 -*-
"""docs/BENCH_CHECKLIST.md → docs/BENCH_CHECKLIST.pdf (A4, 인쇄해 손으로 적는 용도) - 개발 PC 용 (벤치 PC 는 안 씀)

  <문서용 가상환경>/python docs/tools/build_checklist_pdf.py [--fonts 글꼴 폴더] [--out 출력.pdf]

- reportlab 하나만 쓴다. 저장소 requirements.txt 에는 넣지 않는다 (벤치 PC 는 PDF 를 만들지 않음).
  문서용 가상환경을 따로 만들어 설치한다: docs/tools/README.md
- 이 체크리스트에 쓰는 마크다운 일부 (제목 · 문단 · 목록 · 표 · 인용 · 코드 · 그림 · 굵게 · 코드 글자 · 쪽 나눔) 만 읽는다.
  `<!-- pagebreak -->` 줄 = 새 쪽. 다른 HTML 주석은 버림.
- 한글 글꼴 (나눔고딕) 은 저장소에 넣지 않는다. --fonts 폴더 (기본 ~/.local/share/fonts) 의
  NanumGothic-Regular.ttf · NanumGothic-Bold.ttf · NanumGothicCoding-Regular.ttf 를 쓴다.
  나눔고딕에 없는 글자 (⚡ ⚠ ⟲ 등) 는 DejaVu Sans 로, 어느 글꼴에도 없는 그림 글자 (🔎 🔧 🛡) 는 PDF 에서만 뺀다.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(HERE)
SRC = os.path.join(DOCS, "BENCH_CHECKLIST.md")
OUT = os.path.join(DOCS, "BENCH_CHECKLIST.pdf")
DEJAVU = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf"]
FOOTER = "벤치 체크리스트 (Site2 · dpd-site1)"
NAVY = "#1e3a5f"


# ------------------------------------------------------------------ 마크다운 → 블록
def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    cells, cur, in_code, i = [], "", False, 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur += "|"
            i += 2
            continue
        if c == "`":
            in_code = not in_code
        if c == "|" and not in_code:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    cells.append(cur.strip())
    return cells


def parse(md):
    """→ [(종류, 값)] 종류: h1..h4 · p · ul · ol · table · quote · code · img · pagebreak"""
    lines = md.split("\n")
    out, i, n = [], 0, len(lines)
    while i < n:
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if s.startswith("<!--"):
            if "pagebreak" in s:
                out.append(("pagebreak", None))
            while i < n and "-->" not in lines[i]:
                i += 1
            i += 1
            continue
        if s.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append(("code", "\n".join(buf)))
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            out.append(("h%d" % len(m.group(1)), m.group(2)))
            i += 1
            continue
        m = re.match(r"^!\[(.*?)\]\((.*?)\)$", s)
        if m:
            out.append(("img", (m.group(1), m.group(2))))
            i += 1
            continue
        if s.startswith("|"):
            buf = []
            while i < n and lines[i].strip().startswith("|"):
                buf.append(split_row(lines[i]))
                i += 1
            out.append(("table", (buf[0], buf[2:])))
            continue
        if s.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(("quote", parse("\n".join(buf))))
            continue
        if re.match(r"^(-|\d+\.)\s+", s):
            kind = "ol" if re.match(r"^\d+\.", s) else "ul"
            items = []
            while i < n and re.match(r"^\s*(-|\d+\.)\s+", lines[i]):
                items.append(re.sub(r"^\s*(-|\d+\.)\s+", "", lines[i]))
                i += 1
            out.append((kind, items))
            continue
        buf = []
        while i < n and lines[i].strip() and not re.match(r"^\s*(#|\||>|```|!\[|<!--|-\s|\d+\.\s)", lines[i]):
            buf.append(lines[i].strip())
            i += 1
        if not buf:
            buf, i = [s], i + 1
        out.append(("p", buf))
    return out


# ------------------------------------------------------------------ PDF
class Builder:
    def __init__(self, fonts_dir):
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.lib.fonts import addMapping
        self.kr = os.path.join(fonts_dir, "NanumGothic-Regular.ttf")
        need = [self.kr, os.path.join(fonts_dir, "NanumGothic-Bold.ttf"), os.path.join(fonts_dir, "NanumGothicCoding-Regular.ttf")]
        miss = [p for p in need if not os.path.exists(p)]
        if miss:
            raise SystemExit("한글 글꼴이 없음: %s (docs/tools/README.md)" % ", ".join(os.path.basename(p) for p in miss))
        pdfmetrics.registerFont(TTFont("KR", need[0]))
        pdfmetrics.registerFont(TTFont("KR-B", need[1]))
        pdfmetrics.registerFont(TTFont("KRMono", need[2]))
        addMapping("KR", 0, 0, "KR")
        addMapping("KR", 1, 0, "KR-B")
        addMapping("KR", 0, 1, "KR")
        addMapping("KR", 1, 1, "KR-B")
        self.cmap_kr = set(TTFont("KRtmp", need[0]).face.charToGlyph)
        self.cmap_mono = set(TTFont("KRMtmp", need[2]).face.charToGlyph)
        self.cmap_dv = set()
        for p in DEJAVU:
            if os.path.exists(p):
                pdfmetrics.registerFont(TTFont("DV", p))
                self.cmap_dv = set(TTFont("DVtmp", p).face.charToGlyph)
                break
        self.dropped = set()
        self._styles()

    def _styles(self):
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib import colors
        base = dict(fontName="KR", fontSize=9.4, leading=13.2, textColor=colors.HexColor("#111111"))
        self.st = {
            "p": ParagraphStyle("p", spaceBefore=1, spaceAfter=4, **base),
            "cell": ParagraphStyle("cell", fontName="KR", fontSize=8.7, leading=11.6),
            "head": ParagraphStyle("head", fontName="KR-B", fontSize=8.7, leading=11.6),
            "box": ParagraphStyle("box", fontName="KR", fontSize=12, leading=14, alignment=1),
            "li": ParagraphStyle("li", leftIndent=12, bulletIndent=2, spaceAfter=1.5, **base),
            "h1": ParagraphStyle("h1", fontName="KR-B", fontSize=16.5, leading=21, textColor=colors.HexColor(NAVY),
                                 spaceAfter=6),
            "h2": ParagraphStyle("h2", fontName="KR-B", fontSize=13.2, leading=17, textColor=colors.HexColor(NAVY),
                                 spaceBefore=10, spaceAfter=4),
            "h3": ParagraphStyle("h3", fontName="KR-B", fontSize=11, leading=14.5, textColor=colors.HexColor("#12324f"),
                                 spaceBefore=8, spaceAfter=3),
            "code": ParagraphStyle("code", fontName="KRMono", fontSize=7.4, leading=9.8),
            "cap": ParagraphStyle("cap", fontName="KR", fontSize=7.8, leading=10, alignment=1,
                                  textColor=colors.HexColor("#555555"), spaceAfter=4),
        }
        self.st["h4"] = self.st["h3"]

    # 글자 → reportlab 마크업 (없는 글자는 다른 글꼴 · 빼기)
    def _glyphs(self, text, cmap):
        out, cur_dv = [], False
        for ch in text:
            o = ord(ch)
            if ch == "☐":
                ch, o = "□", 0x25A1
            if o in cmap or ch in "\n\t":
                piece, dv = ch, False
            elif o in self.cmap_dv:
                piece, dv = ch, True
            elif 0xFE00 <= o <= 0xFE0F or o == 0x200D:
                continue
            else:
                self.dropped.add(ch)
                continue
            esc = piece.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if dv != cur_dv:
                out.append('<font name="DV">' if dv else "</font>")
                cur_dv = dv
            out.append(esc)
        if cur_dv:
            out.append("</font>")
        return "".join(out)

    def inline(self, s):
        parts = re.split(r"(`[^`]+`)", s)
        out = []
        for p in parts:
            if len(p) >= 2 and p.startswith("`") and p.endswith("`"):
                out.append('<font name="KRMono" backColor="#e9edf1">%s</font>' % self._glyphs(p[1:-1], self.cmap_mono))
            else:
                bits = re.split(r"(\*\*.+?\*\*)", p)
                for b in bits:
                    if b.startswith("**") and b.endswith("**") and len(b) > 4:
                        out.append("<b>%s</b>" % self._glyphs(b[2:-2], self.cmap_kr))
                    else:
                        out.append(self._glyphs(b, self.cmap_kr))
        return "".join(out)

    def para(self, s, style="p"):
        from reportlab.platypus import Paragraph
        return Paragraph(self.inline(s), self.st[style])

    def _widths(self, head, rows, avail):
        from reportlab.lib.units import mm
        fixed = {"#": 13 * mm, "결과": 12 * mm, "같은가": 33 * mm, "같음": 12 * mm}
        w = [fixed.get(h.strip()) for h in head]
        free = [j for j in range(len(head)) if w[j] is None]
        rest = avail - sum(x for x in w if x)
        weights = []
        for j in free:
            lens = [len(re.sub(r"[`*]", "", r[j])) for r in rows if j < len(r)] + [len(head[j]) + 4]
            lens.sort()
            m = lens[int(len(lens) * 0.8)] if lens else 8
            empty_col = all(not (r[j] if j < len(r) else "") for r in rows)
            weights.append(18 if empty_col else max(8, min(m, 90)))
        tot = sum(weights) or 1
        for j, wt in zip(free, weights):
            w[j] = rest * wt / tot
        return w

    def table(self, head, rows, avail):
        from reportlab.platypus import Table, TableStyle, Paragraph
        from reportlab.lib import colors
        data = [[Paragraph(self.inline(h), self.st["head"]) for h in head]]
        memo = len(head) == 1
        for r in rows:
            r = list(r) + [""] * (len(head) - len(r))
            line = []
            for c in r[:len(head)]:
                if c.strip() == "☐":
                    line.append(Paragraph(self._glyphs("☐", self.cmap_kr), self.st["box"]))
                else:
                    line.append(Paragraph(self.inline(c), self.st["cell"]))
            data.append(line)
        widths = self._widths(head, rows, avail)
        heights = [None]
        for r in rows:
            empty = any(not c.strip() for c in r) or len(r) < len(head)
            heights.append(44 if memo else (20 if empty else None))
        t = Table(data, colWidths=widths, rowHeights=heights, repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#7d8b96")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde6ee")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3.5), ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
            ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ]))
        return t

    def image(self, alt, src, avail, max_h, img_scale=1.0):
        from reportlab.platypus import Image, KeepTogether, Paragraph
        from reportlab.lib import utils
        p = os.path.join(DOCS, src)
        if not os.path.exists(p):
            return Paragraph(self._glyphs("[그림 없음: %s]" % src, self.cmap_kr), self.st["p"])
        iw, ih = utils.ImageReader(p).getSize()
        sc = min(avail / iw, max_h / ih, 1.0 * 72 / 110) * img_scale   # 110 dpi 보다 크게 키우지 않음
        img = Image(p, width=iw * sc, height=ih * sc)
        img.hAlign = "CENTER"
        return KeepTogether([img, Paragraph(self.inline(alt), self.st["cap"])])

    def flow(self, blocks, avail, max_img_h, img_scale=1.0):
        from reportlab.platypus import Paragraph, PageBreak, Spacer, Preformatted, Table, TableStyle, KeepTogether
        from reportlab.lib import colors
        out = []
        for kind, val in blocks:
            if kind == "pagebreak":
                out.append(PageBreak())
            elif kind in ("h1", "h2", "h3", "h4"):
                out.append(self.para(val, kind))
                if kind == "h1":
                    out.append(_Rule(avail, NAVY, 1.6))
                elif kind == "h2":
                    out.append(_Rule(avail, "#9fb3c8", 0.8))
            elif kind == "p":
                out.append(Paragraph("<br/>".join(self.inline(b) for b in val), self.st["p"]))
            elif kind in ("ul", "ol"):
                for k, it in enumerate(val):
                    bullet = "%d." % (k + 1) if kind == "ol" else "•"
                    out.append(Paragraph(self.inline(it), self.st["li"], bulletText=bullet))
                out.append(Spacer(1, 3))
            elif kind == "code":
                pre = Preformatted(self._glyphs(val, self.cmap_mono).replace("&lt;", "<").replace("&gt;", ">")
                                   .replace("&amp;", "&").replace('<font name="DV">', "").replace("</font>", ""),
                                   self.st["code"])
                t = Table([[pre]], colWidths=[avail])
                t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f3f5f7")),
                                       ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#cfd8dc")),
                                       ("LEFTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 4),
                                       ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
                out.append(t)
                out.append(Spacer(1, 5))
            elif kind == "table":
                out.append(self.table(val[0], val[1], avail))
                out.append(Spacer(1, 5))
            elif kind == "img":
                out.append(self.image(val[0], val[1], avail, max_img_h, img_scale))
            elif kind == "quote":
                inner = self.flow(val, avail - 16, max_img_h, img_scale)
                rule = any(k == "ol" for k, _v in val) and "보내지 않는다" in str(val)
                t = Table([[inner]], colWidths=[avail])
                t.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ffebee" if rule else "#fff8e1")),
                    ("BOX", (0, 0), (-1, -1), 2.2 if rule else 0, colors.HexColor("#c62828")),
                    ("LINEBEFORE", (0, 0), (0, -1), 5 if rule else 3.5, colors.HexColor("#c62828" if rule else "#e0a100")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
                out.append(KeepTogether([t]))
                out.append(Spacer(1, 5))
        return out


def _Rule(width, color, thick):
    from reportlab.platypus.flowables import HRFlowable
    from reportlab.lib import colors
    return HRFlowable(width="100%", thickness=thick, color=colors.HexColor(color), spaceBefore=0, spaceAfter=5)


def _height(flows, avail, frame_h):
    import io
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import KeepTogether
    canv = Canvas(io.BytesIO())
    h = 0.0
    for f in flows:
        fh = f.wrapOn(canv, avail, frame_h)[1]
        if isinstance(f, KeepTogether):          # KeepTogether.wrap 는 쪼개기를 부르려 0xffffff 를 돌려줌
            fh = f._H
        h += fh + f.getSpaceBefore() + f.getSpaceAfter()
    return h


TAIL_MAX = 0.30      # 쪽 나눔 사이 묶음의 마지막 쪽이 이 비율보다 적게 차면 '거의 빈 쪽' 으로 봄
FIT_MARGIN = 0.95    # 높이 어림의 오차 (표 쪼갬 · 쪽 위 간격) 를 감안해 이만큼만 채움
MIN_IMG_SCALE = 0.6  # 그림은 이보다 작게 줄이지 않음 (글자가 안 읽힘)


def fit_chunk(b, chunk, avail, frame_h, max_img_h):
    """쪽 나눔 사이 묶음 하나 → 흐름. 마지막 쪽에 몇 줄만 넘치면 그 묶음의 그림만 줄여 한 쪽 덜 쓰게 한다.
    → (흐름, 그림 배율, 어림 쪽 수)"""
    import math
    flows = b.flow(chunk, avail, max_img_h)
    h = _height(flows, avail, frame_h)
    pages = max(1, math.ceil(h / frame_h))
    tail = h / frame_h - (pages - 1)
    if os.environ.get("PDF_FIT_DEBUG"):
        print("  묶음 %.2f 쪽: %s" % (h / frame_h, next((v for k, v in chunk if k.startswith("h")), "?")))
    if pages == 1 or tail > TAIL_MAX or not any(k == "img" for k, _v in chunk):
        return flows, 1.0, pages
    target = (pages - 1) * frame_h * FIT_MARGIN
    lo, hi = MIN_IMG_SCALE, 1.0
    if _height(b.flow(chunk, avail, max_img_h, lo), avail, frame_h) > target:
        return flows, 1.0, pages              # 그림을 다 줄여도 안 됨 → 그대로 둠
    for _ in range(12):
        mid = (lo + hi) / 2
        if _height(b.flow(chunk, avail, max_img_h, mid), avail, frame_h) <= target:
            lo = mid
        else:
            hi = mid
    return b.flow(chunk, avail, max_img_h, lo), lo, pages - 1


def build(src, out, fonts_dir):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, PageBreak
    with open(src, encoding="utf-8") as f:
        blocks = parse(f.read())
    b = Builder(fonts_dir)
    lm = rm = 12 * mm
    avail = A4[0] - lm - rm
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=lm, rightMargin=rm, topMargin=12 * mm, bottomMargin=15 * mm,
                            title="벤치 PC 확인 체크리스트 (Site2)", author="dpd-site1", subject="PA Bench Monitor",
                            creator="docs/tools/build_checklist_pdf.py")
    frame_h = doc.height - 12                 # Frame 위 · 아래 여백 6 pt 씩
    chunks, cur = [], []
    for blk in blocks:
        if blk[0] == "pagebreak":
            chunks.append(cur)
            cur = []
        else:
            cur.append(blk)
    chunks.append(cur)
    story = []
    for k, chunk in enumerate(chunks):
        if k:
            story.append(PageBreak())
        flows, sc, _pages = fit_chunk(b, chunk, avail, frame_h, 125 * mm)
        if sc < 1.0:
            head = next((v for kk, v in chunk if kk.startswith("h")), "?")
            print("그림 %.0f%% 로 줄여 한 쪽에 맞춤: %s" % (sc * 100, head))
        story.extend(flows)

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("KR", 7.8)
        canvas.setFillGray(0.4)
        canvas.drawCentredString(A4[0] / 2, 8 * mm, "%s · %d 쪽" % (FOOTER, d.page))
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return b.dropped


def main():
    args = sys.argv[1:]
    fonts = args[args.index("--fonts") + 1] if "--fonts" in args else os.path.expanduser("~/.local/share/fonts")
    out = args[args.index("--out") + 1] if "--out" in args else OUT
    dropped = build(SRC, out, fonts)
    print("PDF: %s (%d KB)" % (os.path.basename(out), os.path.getsize(out) // 1024))
    if dropped:
        print("PDF 에서 뺀 글자 (글꼴에 없음): %s" % " ".join(sorted(dropped)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
