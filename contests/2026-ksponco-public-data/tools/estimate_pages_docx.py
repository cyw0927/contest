"""
기획서 분량 '추정'용: plan-content.md를 HWPX와 같은 용지·여백·글자 크기로 DOCX에 옮긴 뒤
Word로 PDF를 만들어 쪽수를 센다. 한글(HWP)의 실제 쪽수와 다를 수 있으므로 참고값이다.
제출용이 아니다(공식 서식 표·머리글 모양을 재현하지 않음).

실행: python tools/estimate_pages_docx.py   (Windows + Microsoft Word 필요, pip install python-docx)
출력: plan/_estimate/summary.docx/.pdf, detail.docx/.pdf, 쪽수 출력
"""
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "plan/_estimate"
OUT.mkdir(parents=True, exist_ok=True)
FONT = "맑은 고딕"

# 공식 서식 상세 기획서의 칸 머리글(원문과 비슷한 분량을 차지하도록)
HEAD = {"d_1-1": "1. 서비스 개요\n1-1. 활용사례명", "d_1-2": "1-2. 서비스 소개 및 주요 기능", "d_1-3": "1-3. 서비스 확인 방법",
        "d_2-1": "2. 공공데이터 활용 우수성\n2-1. 활용 공공데이터", "d_2-2": "2-2. 서비스 배경, 우수성 및 차별성", "d_3": "3. 구체성",
        "d_4": "4. 활용 적절성(사회적 가치)", "d_5": "5. 실현 가능성"}


def style(doc):
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(25)  # 서식 표 칸 폭(약 160mm)에 맞춤
    sec.top_margin = sec.bottom_margin = Mm(20)
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(11)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    st.paragraph_format.line_spacing = Pt(17.6)  # 한글 줄간격 160% × 11pt
    st.paragraph_format.space_after = Pt(0)


def blocks(src):
    t = re.sub(r"<!--.*?-->", "", src, flags=re.S)
    out = {}
    for sec in re.split(r"^@@", t, flags=re.M)[1:]:
        name, body = sec.split("\n", 1)
        out[name.strip()] = body
    return out


def emit(doc, body):
    rows = []

    def flush():
        if not rows:
            return
        n = max(len(r) for r in rows)
        tb = doc.add_table(rows=len(rows), cols=n)
        tb.style = "Table Grid"
        tb.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, r in enumerate(rows):
            for j in range(n):
                cell = tb.cell(i, j)
                cell.text = r[j] if j < len(r) else ""
                for p in cell.paragraphs:
                    p.paragraph_format.line_spacing = Pt(16)  # 160% × 10pt
                    for run in p.runs:
                        run.font.size = Pt(10)
        rows.clear()
        doc.add_paragraph("")

    for line in body.splitlines():
        if not line.strip():
            continue
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
            continue
        flush()
        m = re.match(r"!\[(.*)\]\((.+)\)$", line.strip())
        if m:
            doc.add_picture(str(BASE / m.group(2)), width=Mm(160))
            doc.add_paragraph(m.group(1))
        elif line.startswith("# "):
            p = doc.add_paragraph()
            p.add_run(line[2:]).bold = True
        else:
            doc.add_paragraph(line.strip())
    flush()


def to_pdf(docx: Path) -> int:
    pdf = docx.with_suffix(".pdf")
    ps = f"""$w = New-Object -ComObject Word.Application; $w.Visible=$false
$d = $w.Documents.Open('{docx}'); $d.ExportAsFixedFormat('{pdf}', 17); $n = $d.ComputeStatistics(2); $d.Close(0); $w.Quit(); Write-Output $n"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return int(re.findall(r"\d+", r.stdout)[-1])


def main():
    b = blocks((BASE / "plan/plan-content.md").read_text(encoding="utf-8"))
    d1 = Document(); style(d1)
    p = d1.add_paragraph(); p.add_run("기획 요약서").bold = True
    emit(d1, b["summary"])
    f1 = OUT / "summary.docx"; d1.save(f1)
    d2 = Document(); style(d2)
    p = d2.add_paragraph(); p.add_run("상세 기획서").bold = True
    for k, h in HEAD.items():
        for line in h.split("\n"):
            q = d2.add_paragraph(); q.add_run(line).bold = True
        emit(d2, b[k])
    f2 = OUT / "detail.docx"; d2.save(f2)
    n1, n2 = to_pdf(f1), to_pdf(f2)
    print(f"요약서 추정 {n1}쪽 (기준 1쪽), 상세 기획서 추정 {n2}쪽 (기준 10쪽)")
    return 0 if (n1 <= 1 and n2 <= 10) else 1


if __name__ == "__main__":
    sys.exit(main())
