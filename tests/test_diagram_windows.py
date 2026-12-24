"""Galeria, navegador e estilo em lote: render atual, campos e teclado (§61)."""
from __future__ import annotations

import pytest

from conftest import DIAGRAM_RECT, SECOND_DIAGRAM_RECT, make_pdf, process_until

QtCore = pytest.importorskip("PySide6.QtCore")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from chess_pdf_editor.gallery import GalleryDialog  # noqa: E402
from chess_pdf_editor.navigator import DiagramNavigatorDialog  # noqa: E402
from chess_pdf_editor.style_batch import StyleBatchDialog  # noqa: E402
from chess_pdf_editor.types import OverlayOperation  # noqa: E402

FEN = "8/8/8/4k3/8/8/4K3/8"
OUTRA_FEN = "8/8/8/3qk3/8/8/4K3/8"


@pytest.fixture
def pdf(tmp_path):
    return str(make_pdf(tmp_path / "livro.pdf", pages=3))


def _operacoes() -> list[OverlayOperation]:
    return [
        OverlayOperation(page_num=0, rect_pdf=DIAGRAM_RECT, fen=FEN),
        OverlayOperation(page_num=0, rect_pdf=SECOND_DIAGRAM_RECT, fen=OUTRA_FEN),
        OverlayOperation(page_num=2, rect_pdf=DIAGRAM_RECT, fen=FEN),
    ]


def _recomecar(dialog) -> None:
    if isinstance(dialog, GalleryDialog):
        dialog.rebind(dialog._operations)
    else:
        dialog.refresh_now()


@pytest.mark.parametrize("janela", [GalleryDialog, DiagramNavigatorDialog, StyleBatchDialog])
def test_a_cancelled_render_does_not_orphan_the_next_one(qapp, pdf, janela) -> None:
    """Órfão, o render novo sobrevivia à janela e derrubava o processo."""
    dialog = janela(pdf, _operacoes())
    try:
        assert dialog._worker.wait(20000)  # emitiu tudo; nada foi entregue ainda
        _recomecar(dialog)
        novo = dialog._worker
        QtCore.QCoreApplication.sendPostedEvents(dialog)
        assert dialog._worker is novo
        assert process_until(qapp, lambda: dialog._worker is None), "o novo nunca terminou"
    finally:
        dialog.close()
        dialog.deleteLater()


def test_a_late_thumbnail_does_not_land_on_another_diagram(qapp, pdf) -> None:
    operacoes = _operacoes()
    dialog = GalleryDialog(pdf, operacoes)
    try:
        assert dialog._worker.wait(20000)
        dialog.rebind(operacoes[1:])
        QtCore.QCoreApplication.sendPostedEvents(dialog)
        assert dialog.list_widget.item(0).icon().isNull()
    finally:
        dialog.close()
        dialog.deleteLater()


def test_finished_renders_are_released(qapp, pdf) -> None:
    dialog = DiagramNavigatorDialog(pdf, _operacoes())
    try:
        for posicao in (1, 2, 0):
            dialog._go_to(posicao)
        assert process_until(qapp, lambda: dialog._worker is None)
        assert process_until(qapp, lambda: not dialog.findChildren(QtCore.QThread), 5.0)
    finally:
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize("janela", [GalleryDialog, DiagramNavigatorDialog])
def test_editing_one_field_leaves_the_others_as_they_are_now(qapp, pdf, janela) -> None:
    operacao = _operacoes()[0]
    dialog = janela(pdf, [operacao])
    try:
        if janela is GalleryDialog:
            dialog.list_widget.setCurrentRow(0)
        operacao.border_width_pt = 2.0  # a janela principal mudou depois
        dialog.move_spin.setValue(5)
        assert (operacao.fullmove_number, operacao.border_width_pt) == (5, 2.0)
    finally:
        dialog.close()
        dialog.deleteLater()


def test_enter_in_the_page_filter_does_not_clear_it(qapp, pdf) -> None:
    from PySide6 import QtTest

    dialog = GalleryDialog(pdf, _operacoes())
    try:
        dialog.show()
        dialog.filter_page_from.setValue(3)
        dialog.filter_page_from.setFocus()
        QtTest.QTest.keyClick(dialog.filter_page_from, QtCore.Qt.Key_Return)
        assert dialog.filter_page_from.value() == 3
    finally:
        dialog.close()
        dialog.deleteLater()
