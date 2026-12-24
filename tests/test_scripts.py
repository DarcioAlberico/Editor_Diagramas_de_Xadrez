"""Os scripts de linha de comando fazem o mesmo que o aplicativo (§61)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import DIAGRAM_RECT, make_pdf

fitz = pytest.importorskip("fitz")

from chess_pdf_editor.project_state import ProjectState, save_project_state  # noqa: E402
from chess_pdf_editor.types import OverlayOperation  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
FEN = "8/8/8/4k3/8/8/4K3/8"


def _run(script: str, *args: object) -> None:
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *map(str, args)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def _projeto(path: Path, pdf: Path, fen: str = FEN, **kwargs) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    save_project_state(
        str(path),
        ProjectState(
            source_pdf=str(pdf),
            source_pdf_fingerprint={},
            operations=[OverlayOperation(page_num=0, rect_pdf=DIAGRAM_RECT, fen=fen)],
            **kwargs,
        ),
    )
    return path


def test_the_batch_export_honours_the_coordinate_eraser(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "livro.pdf", pages=1)
    doc = fitz.open(str(pdf))
    x0, _y0, x1, y1 = DIAGRAM_RECT
    doc[0].insert_text(fitz.Point(x0 + 4, y1 + 10), "abcdefgh", fontsize=(x1 - x0) / 5)
    doc.save(str(tmp_path / "coord.pdf"))
    doc.close()
    projeto = _projeto(tmp_path / "p.json", tmp_path / "coord.pdf", erase_coordinates=True)

    _run("batch_replace.py", "--project", projeto, "--output", tmp_path / "saida.pdf")

    result = fitz.open(str(tmp_path / "saida.pdf"))
    try:
        assert "abcdefgh" not in result[0].get_text("text")
    finally:
        result.close()


def test_two_projects_with_the_same_name_keep_their_own_images(tmp_path: Path) -> None:
    """`livro_a/projeto.json` e `livro_b/projeto.json`: a segunda imagem cobria a
    primeira, e as duas linhas do dataset apontavam para o mesmo recorte."""
    pdf = make_pdf(tmp_path / "livro.pdf", pages=1)
    projetos = [_projeto(tmp_path / pasta / "projeto.json", pdf) for pasta in ("a", "b")]
    labels = tmp_path / "labels.jsonl"
    _run(
        "collect_project_labels.py",
        "--projects", *projetos,
        "--images-dir", tmp_path / "imagens",
        "--labels", labels,
    )
    imagens = [json.loads(line)["image"] for line in labels.read_text("utf-8").splitlines()]
    assert len(set(imagens)) == 2
