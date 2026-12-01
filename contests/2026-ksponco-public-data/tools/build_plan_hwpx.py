"""공식 서식 HWP를 열어 기획서 본문(plan/plan-content.md)을 채운 HWPX 두 개를 만든다.

  plan/K-Show-Day_기획서.hwpx            기획 요약서 + 상세 기획서
  plan/K-Show-Day_참가신청서_동의서.hwpx  참가신청서(활용사례 칸만 채움) + 개인정보 동의서

개인정보 칸은 비워 둔다. 팀이 채운 파일은 공개 저장소에 올리지 않는다.
실행:  python contests/2026-ksponco-public-data/tools/build_plan_hwpx.py
필요:  pip install python-hwpx
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from hwpx import HwpxDocument
from hwpx._document.media import add_image  # 그림 바이너리 등록 (공개 add_picture는 본문 끝에만 넣음)
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FORM = ROOT / "forms" / "official-contest-guide.hwp"
CONTENT = ROOT / "plan" / "plan-content.md"
OUT_PLAN = ROOT / "plan" / "K-Show-Day_기획서.hwpx"
OUT_APP = ROOT / "plan" / "K-Show-Day_참가신청서_동의서.hwpx"

# 공식 서식에서 쓰는 스타일 번호 (header.xml 기준)
HEAD_PARA, HEAD_CHAR = "3", "18"     # 상세 기획서 '1-1.' 소제목과 같은 모양
BODY_PARA, BODY_CHAR = "0", "1"      # 11pt 검정 본문
BULLET_PARA = "33"                   # 내어쓰기 문단

# 서식 안 문단 번호 (section 0)
P_APP_TITLE, P_APP_TABLE, P_CONSENT_TITLE, P_CONSENT = 48, 49, 50, 51
P_PLAN_TITLE, P_PLAN_NOTE, P_SUMMARY, P_DETAIL = 52, 53, 55, 57

# 상세 기획서 표: 안내 문구(회색)가 있던 행 -> 원고 칸 이름
DETAIL_ROWS = {2: "d_1-1", 4: "d_1-2", 6: "d_1-3", 9: "d_2-1", 11: "d_2-2",
               13: "d_3", 15: "d_4", 17: "d_5"}


def parse_content(path: Path) -> dict[str, list[tuple[str, object]]]:
    text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S)
    blocks: dict[str, list[tuple[str, object]]] = {}
    current = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("@@"):
            current = blocks.setdefault(line[2:].strip(), [])
            continue
        if current is None or not line.strip():
            continue
        image = re.match(r"!\[(.*)\]\((.+)\)$", line.strip())
        if image:
            current.append(("image", (image.group(1).strip(), image.group(2).strip())))
        elif line.startswith("|"):
            row = [c.strip() for c in line.strip().strip("|").split("|")]
            if current and current[-1][0] == "table":
                current[-1][1].append(row)
            else:
                current.append(("table", [row]))
        elif line.startswith("# "):
            current.append(("head", line[2:].strip()))
        elif line.startswith("- "):
            current.append(("bullet", line[2:].strip()))
        else:
            current.append(("body", line.strip()))
    return blocks


def column_weights(rows: list[list[str]]) -> list[float]:
    cols = len(rows[0])
    longest = [max(len(r[i]) if i < len(r) else 0 for r in rows) for i in range(cols)]
    return [max(4, min(n, 40)) for n in longest]


def add_cell_image(doc, cell, rel_path: str, caption: str, width: int) -> None:
    path = ROOT / rel_path
    with Image.open(path) as im:
        w, h = im.size
    stored = add_image(doc, path.read_bytes(), path.suffix.lstrip(".").lower())
    para = cell.add_paragraph("", para_pr_id_ref=BODY_PARA, char_pr_id_ref=BODY_CHAR)
    para.add_picture(str(stored), width=width, height=round(width * h / w), alignment="CENTER")
    if caption:
        cell.add_paragraph(caption, para_pr_id_ref=BODY_PARA, char_pr_id_ref=BODY_CHAR)


def fill_cell(doc, cell, items, width: int) -> None:
    old = list(cell.paragraphs)
    for kind, value in items:
        if kind == "image":
            caption, rel_path = value
            add_cell_image(doc, cell, rel_path, caption, width)
        elif kind == "head":
            cell.add_paragraph(value, para_pr_id_ref=HEAD_PARA, char_pr_id_ref=HEAD_CHAR)
        elif kind == "bullet":
            cell.add_paragraph("- " + value, para_pr_id_ref=BULLET_PARA, char_pr_id_ref=BODY_CHAR)
        elif kind == "body":
            cell.add_paragraph(value, para_pr_id_ref=BODY_PARA, char_pr_id_ref=BODY_CHAR)
        elif kind == "table":
            rows = value
            ncols = len(rows[0])
            table = cell.add_table(len(rows), ncols, width=width)
            for r, row in enumerate(rows):
                for c in range(ncols):
                    table.set_cell_text(r, c, row[c] if c < len(row) else "")
            table.set_column_widths(column_weights(rows))
            for c in range(ncols):
                table.set_cell_shading(0, c, "#E7ECF5")
            table.set_header_rows(1, repeat=True)
            cell.add_paragraph("", para_pr_id_ref=BODY_PARA, char_pr_id_ref=BODY_CHAR)
    for p in old:  # 서식의 회색 안내 문구 제거
        p.remove()


def remove_paragraphs(doc, keep: set[int]) -> None:
    paras = list(doc.sections[0].paragraphs)
    for i in range(len(paras) - 1, 0, -1):  # 0번 문단은 구역 설정이므로 남긴다
        if i not in keep:
            paras[i].remove()


def build_plan(blocks) -> None:
    doc = HwpxDocument.open(FORM)
    paras = doc.sections[0].paragraphs
    summary_cell = paras[P_SUMMARY].tables[0].cell(0, 0)
    fill_cell(doc, summary_cell, blocks["summary"], width=44000)
    detail = paras[P_DETAIL].tables[0]
    for row, name in DETAIL_ROWS.items():
        fill_cell(doc, detail.cell(row, 0), blocks[name], width=45500)
    remove_paragraphs(doc, keep=set(range(P_PLAN_TITLE, P_DETAIL + 1)))
    doc.save(OUT_PLAN)


def build_application(blocks) -> None:
    doc = HwpxDocument.open(FORM)
    table = doc.sections[0].paragraphs[P_APP_TABLE].tables[0]
    table.set_cell_text(0, 1, "☐ 개인   ■ 팀")  # 3인 팀 참가(성명·연락처는 팀이 비공개본에 직접 기재)
    table.set_cell_text(0, 6, "■ 활용 사례")
    table.set_cell_text(11, 2, " ".join(v for _, v in blocks["app_title"]))
    table.set_cell_text(12, 2, " ".join(v for _, v in blocks["app_data"]))
    table.set_cell_text(13, 2, " ".join(v for _, v in blocks["app_overview"]))
    remove_paragraphs(doc, keep={P_APP_TITLE, P_APP_TABLE, P_CONSENT_TITLE, P_CONSENT})
    doc.save(OUT_APP)


def main() -> int:
    blocks = parse_content(CONTENT)
    build_plan(blocks)
    build_application(blocks)
    for out in (OUT_PLAN, OUT_APP):
        print(f"saved {out.relative_to(ROOT)} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
