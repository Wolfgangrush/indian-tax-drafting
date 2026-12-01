"""Tests for DOCX generation and post-pandoc table-width enforcement scripts."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE_SKILL_DIR = REPO_ROOT / "skills" / "_tax_drafting_base"
BUILD_SCRIPT = BASE_SKILL_DIR / "build_reference_docx.py"
FIX_TABLES_SCRIPT = BASE_SKILL_DIR / "fix_docx_tables.py"
PAIR_SCRIPT = BASE_SKILL_DIR / "pair_md_to_docx.sh"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_reference_docx_styles_and_content(tmp_path: Path) -> None:
    """build_reference_docx.py locks Heading 3 left-aligned without underline and uses direct-tax demo text."""
    out_docx = tmp_path / "reference.docx"
    subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), str(out_docx)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert out_docx.exists()

    doc = Document(str(out_docx))

    normal = doc.styles["Normal"]
    assert normal.font.name == "Times New Roman"
    assert normal.font.size == Pt(14)

    h1 = doc.styles["Heading 1"]
    assert h1.font.bold is True
    assert not h1.font.underline
    assert h1.paragraph_format.alignment == WD_ALIGN_PARAGRAPH.CENTER

    h2 = doc.styles["Heading 2"]
    assert h2.font.bold is True
    assert h2.font.underline is True
    assert h2.paragraph_format.alignment == WD_ALIGN_PARAGRAPH.CENTER

    h3 = doc.styles["Heading 3"]
    assert h3.font.bold is True
    assert not h3.font.underline
    assert h3.paragraph_format.alignment == WD_ALIGN_PARAGRAPH.LEFT

    section = doc.sections[0]
    header_xml = section.header._element.xml
    assert "PAGE" in header_xml
    footer_text = "".join(p.text for p in section.footer.paragraphs).strip()
    assert footer_text == ""

    body_text = "\n".join(p.text for p in doc.paragraphs)
    assert "INCOME-TAX APPELLATE TRIBUNAL" in body_text
    assert "Income-tax Act 1961" in body_text
    assert "WRIT PETITION" not in body_text
    assert "Indian Evidence Act" not in body_text


@pytest.mark.parametrize(
    ("n_cols", "expected_pct"),
    [
        (5, [8, 8, 60, 14, 10]),
        (4, [10, 10, 65, 15]),
        (3, [10, 75, 15]),
        (2, [18, 82]),
        (6, [100 / 6] * 6),
    ],
)
def test_fix_docx_tables_profiles(n_cols: int, expected_pct: list[float]) -> None:
    """fix_docx_tables.py enforces fixed layout, grid widths, and bold centered header row."""
    mod = _load_module("fix_docx_tables", FIX_TABLES_SCRIPT)

    doc = Document()
    table = doc.add_table(rows=2, cols=n_cols)
    for col_idx in range(n_cols):
        table.cell(0, col_idx).text = f"H{col_idx}"
        table.cell(1, col_idx).text = f"V{col_idx}"

    mod.fix_table(table)

    tbl_pr = table._tbl.tblPr
    layouts = tbl_pr.findall(qn("w:tblLayout"))
    assert len(layouts) == 1
    assert layouts[0].get(qn("w:type")) == "fixed"

    tbl_grid = table._tbl.find(qn("w:tblGrid"))
    assert tbl_grid is not None
    grid_cols = tbl_grid.findall(qn("w:gridCol"))
    assert len(grid_cols) == n_cols
    expected_twips = [
        str(int((mod.USABLE_WIDTH_CM * pct / 100) * 567)) for pct in expected_pct
    ]
    assert [el.get(qn("w:w")) for el in grid_cols] == expected_twips

    for cell in table.rows[0].cells:
        for para in cell.paragraphs:
            assert para.alignment == WD_ALIGN_PARAGRAPH.CENTER
            for run in para.runs:
                assert run.bold is True


def test_fix_docx_tables_cli_writes_output_copy(tmp_path: Path) -> None:
    """fix_docx_tables.py CLI writes fixed output to a separate destination path."""
    in_docx = tmp_path / "in.docx"
    out_docx = tmp_path / "out.docx"
    doc = Document()
    tbl = doc.add_table(rows=2, cols=3)
    tbl.cell(0, 0).text = "Sr.No"
    tbl.cell(0, 1).text = "Particulars"
    tbl.cell(0, 2).text = "Date"
    doc.save(str(in_docx))

    subprocess.run(
        [sys.executable, str(FIX_TABLES_SCRIPT), str(in_docx), str(out_docx)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert out_docx.exists()
    fixed_doc = Document(str(out_docx))
    layouts = fixed_doc.tables[0]._tbl.tblPr.findall(qn("w:tblLayout"))
    assert len(layouts) == 1
    assert layouts[0].get(qn("w:type")) == "fixed"


def test_pair_md_to_docx_script_guards(tmp_path: Path) -> None:
    """pair_md_to_docx.sh passes bash -n, quotes paths, and returns expected exit codes."""
    script_text = PAIR_SCRIPT.read_text(encoding="utf-8")
    assert '"$INPUT_MD"' in script_text
    assert '"$OUTPUT_DOCX"' in script_text
    assert '"$REF_DOCX"' in script_text

    bash_bin = shutil.which("bash")
    if bash_bin is None:
        pytest.skip("bash not available")

    subprocess.run([bash_bin, "-n", str(PAIR_SCRIPT)], check=True)

    no_arg = subprocess.run(
        [bash_bin, str(PAIR_SCRIPT)],
        capture_output=True,
        text=True,
    )
    assert no_arg.returncode == 1

    missing_md = subprocess.run(
        [bash_bin, str(PAIR_SCRIPT), str(tmp_path / "does not exist.md")],
        capture_output=True,
        text=True,
    )
    assert missing_md.returncode == 2
