"""Modo Estudo: o que os botões, o teclado e o tabuleiro fazem de fato (§61)."""
from __future__ import annotations

import chess
import pytest

from conftest import DIAGRAM_RECT, make_pdf

QtCore = pytest.importorskip("PySide6.QtCore")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
QtTest = pytest.importorskip("PySide6.QtTest")

from chess_pdf_editor.types import OverlayOperation  # noqa: E402
from chess_pdf_editor.widgets import StudyBoardWidget  # noqa: E402

PROMOCAO = "8/4P3/8/8/2k5/8/8/4K3 w - - 0 1"


def _clicar(board: StudyBoardWidget, *casas: str) -> None:
    for casa in casas:
        row, col = board._square_to_display(chess.parse_square(casa))
        board._buttons[row][col].click()


# ---------------------------------------------------------------------------
# Vez de jogar
# ---------------------------------------------------------------------------


def test_the_side_combo_keeps_a_line_that_was_rewound(main_window) -> None:
    """Voltar ao começo não é apagar a linha: ela continua à frente."""
    panel = main_window.study_panel
    _clicar(panel.study_board, "e2", "e4")
    panel._undo()

    panel.side_combo.setCurrentIndex(panel.side_combo.findData("b"))

    assert [m["san"] for m in panel.study_board.move_tree()] == ["e4"]
    assert panel.side_combo.currentData() == "w"


# ---------------------------------------------------------------------------
# Ctrl+Z / Ctrl+Y
# ---------------------------------------------------------------------------


def test_undo_in_study_mode_follows_the_line(main_window, qapp) -> None:
    """A ação só ligava se a *edição* tivesse o que desfazer: Ctrl+Z não fazia nada."""
    main_window.show()
    qapp.processEvents()
    main_window._set_mode("study")
    assert not main_window.act_undo.isEnabled()

    _clicar(main_window.study_panel.study_board, "e2", "e4")
    assert main_window.act_undo.isEnabled() and not main_window.act_redo.isEnabled()

    main_window.act_undo.trigger()
    assert main_window.study_panel.study_board.current_ply() == 0
    assert main_window.act_redo.isEnabled() and not main_window.act_undo.isEnabled()

    main_window._set_mode("edit")
    assert not main_window.act_redo.isEnabled(), "a edição não tem nada para refazer"


def test_undo_in_edit_mode_still_belongs_to_the_edits(main_window, qapp, tmp_path) -> None:
    main_window.show()
    qapp.processEvents()
    main_window._open_pdf(str(make_pdf(tmp_path / "livro.pdf")), clear_ops=True)
    main_window.operations.append(
        OverlayOperation(page_num=0, rect_pdf=DIAGRAM_RECT, fen="8/8/8/4k3/8/8/4K3/8")
    )
    main_window._commit_history("Adicionar")
    main_window._set_mode("study")
    assert not main_window.act_undo.isEnabled()
    main_window._set_mode("edit")
    assert main_window.act_undo.isEnabled()
    assert "Adicionar" in main_window.act_undo.text()


# ---------------------------------------------------------------------------
# Partida inicial
# ---------------------------------------------------------------------------


def test_the_starting_position_selects_nothing_on_the_page(main_window, tmp_path) -> None:
    """Ela não veio de lugar nenhum da página: a seleção de área zero virava o alvo."""
    main_window._open_pdf(str(make_pdf(tmp_path / "livro.pdf")), clear_ops=True)
    main_window._study_starting_position()
    assert main_window.page_widget.selection_rect() is None
    assert main_window.page_widget._study_rects == []


# ---------------------------------------------------------------------------
# Promoção
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("escolha, san", [(chess.KNIGHT, "e8=N"), (chess.QUEEN, "e8=Q")])
def test_the_player_chooses_the_promotion(qapp, monkeypatch, escolha, san) -> None:
    board = StudyBoardWidget()
    board.set_start_fen(PROMOCAO)
    monkeypatch.setattr(board, "_ask_promotion", lambda: escolha)
    _clicar(board, "e7", "e8")
    assert board.san_line() == [san]


def test_giving_up_the_promotion_plays_nothing(qapp, monkeypatch) -> None:
    board = StudyBoardWidget()
    board.set_start_fen(PROMOCAO)
    monkeypatch.setattr(board, "_ask_promotion", lambda: None)
    _clicar(board, "e7", "e8")
    assert board.san_line() == []


def test_the_promotion_menu_offers_the_four_pieces(qapp) -> None:
    """Sem isto o menu poderia oferecer o que quisesse e os outros testes passariam."""
    oferecidas = []

    def _usar_o_menu() -> None:
        menu = QtWidgets.QApplication.activePopupWidget()
        oferecidas.extend(action.text() for action in menu.actions())
        menu.setActiveAction(menu.actions()[1])
        QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Return)

    board = StudyBoardWidget()
    QtCore.QTimer.singleShot(50, _usar_o_menu)
    assert board._ask_promotion() == chess.ROOK
    assert oferecidas == ["Dama", "Torre", "Bispo", "Cavalo"]


# ---------------------------------------------------------------------------
# Prévia ao vivo × arrasto
# ---------------------------------------------------------------------------


def test_the_live_preview_waits_for_the_drag(main_window, qapp, tmp_path) -> None:
    """A prévia troca o bitmap, e trocar o bitmap soltava a seleção no meio do gesto."""
    main_window.show()
    main_window._open_pdf(str(make_pdf(tmp_path / "livro.pdf")), clear_ops=True)
    main_window.operations.append(
        OverlayOperation(page_num=0, rect_pdf=DIAGRAM_RECT, fen="8/8/8/4k3/8/8/4K3/8")
    )
    main_window.act_toggle_preview.setChecked(True)
    page = main_window.page_widget
    inicio, fim = QtCore.QPoint(20, 20), QtCore.QPoint(120, 120)

    QtTest.QTest.mousePress(page, QtCore.Qt.LeftButton, pos=inicio)
    main_window._refresh_result_preview()
    QtTest.QTest.mouseMove(page, fim)
    QtTest.QTest.mouseRelease(page, QtCore.Qt.LeftButton, pos=fim)

    assert page.selection_rect() == pytest.approx((20, 20, 120, 120), abs=2)
    assert main_window._preview_timer.isActive(), "a prévia adiada tem de voltar depois"
