"""O texto do modo Estudo pertence à posição que está no tabuleiro (§61).

A lista selecionava uma linha sem carregá-la, e a próxima gravação escrevia o
tabuleiro de uma posição na entrada de outra.
"""
from __future__ import annotations

import chess
import pytest

from conftest import DIAGRAM_RECT, make_pdf

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from chess_pdf_editor.autosave import write_project_atomically  # noqa: E402
from chess_pdf_editor.study import StudyGame, validate_pgn  # noqa: E402
from chess_pdf_editor.types import StudyPosition  # noqa: E402

FEN = "4k3/8/8/8/8/8/4P3/4K3"
OUTRA_FEN = "8/8/4k3/8/8/4K3/8/8"


@pytest.fixture
def janela(main_window, tmp_path):
    main_window._open_pdf(str(make_pdf(tmp_path / "livro.pdf")), clear_ops=True)
    return main_window


def _jogar(window, *lances: str) -> None:
    board = window.study_panel.study_board
    for uci in lances:
        move = chess.Move.from_uci(uci)
        for square in (move.from_square, move.to_square):
            board._on_square_clicked(*board._square_to_display(square))


def _posicao(texto: str, **campos) -> StudyPosition:
    return StudyPosition(
        **{
            "page_num": 0,
            "rect_pdf": DIAGRAM_RECT,
            "fen": FEN,
            "pgn": f'[SetUp "1"]\n[FEN "{FEN} w - - 0 1"]\n\n{{ {texto} }} 1. e4 *',
            "move_comments": {"0": {"before": texto, "after": ""}},
            **campos,
        }
    )


def _importar(window, monkeypatch, tmp_path, conteudo: bytes) -> None:
    arquivo = tmp_path / "partida.pgn"
    arquivo.write_bytes(conteudo)
    monkeypatch.setattr(
        QtWidgets.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(arquivo), ""))
    )
    window.study_panel._import_pgn()


# -- a entrada certa -------------------------------------------------------


def test_loading_a_project_does_not_rewrite_a_position_nobody_opened(janela, tmp_path) -> None:
    estado = janela._current_project_state()
    estado.study_positions = [_posicao("primeira"), _posicao("uma hora de texto")]
    projeto = tmp_path / "p.json"
    write_project_atomically(str(projeto), estado)
    assert janela._load_project_from_path(str(projeto), show_dialogs=False)

    janela.study_positions_list.setCurrentRow(0)

    segunda = janela.study_positions[1]
    assert segunda.move_comments == {"0": {"before": "uma hora de texto", "after": ""}}
    assert "1. e4" in segunda.pgn


def test_studying_a_selection_shows_that_diagram_the_first_time(janela) -> None:
    janela.fen_edit.setText(FEN)
    janela.page_widget.set_selection_rect((200, 600, 520, 920))
    janela._study_selection()
    assert janela.study_panel.study_board.current_fen().split()[0] == FEN


def test_loading_the_editor_position_leaves_the_saved_one_alone(janela) -> None:
    janela._study_starting_position()
    _jogar(janela, "e2e4")
    janela.study_comment_after_edit.setPlainText("meu comentario")
    antes = janela.study_positions[0].pgn

    janela.fen_edit.setText(OUTRA_FEN)
    janela._load_editor_position_into_study()
    _jogar(janela, "e3e4")
    janela.study_comment_after_edit.setPlainText("solto")

    (salva,) = janela.study_positions
    assert salva.pgn == antes
    assert salva.move_comments == {"e2e4": {"before": "", "after": "meu comentario"}}


def test_removing_a_position_does_not_write_it_into_its_neighbour(janela) -> None:
    janela.study_positions.extend([_posicao("vizinha"), _posicao("some", fen=OUTRA_FEN, pgn="")])
    janela._refresh_study_positions_list()
    janela.study_positions_list.setCurrentRow(1)
    janela._remove_selected_study_position()
    janela.study_comment_before_edit.setPlainText("nota")
    (vizinha,) = janela.study_positions
    assert FEN in vizinha.pgn and "1. e4" in vizinha.pgn


# -- comentários -----------------------------------------------------------


def test_going_back_in_the_line_keeps_the_comments_ahead(janela) -> None:
    janela._study_starting_position()
    _jogar(janela, "e2e4", "e7e5", "g1f3")
    janela.study_comment_after_edit.setPlainText("desenvolve")
    janela.study_panel._undo()
    janela.study_panel._redo()
    assert janela.study_comment_after_edit.toPlainText() == "desenvolve"


def test_resetting_the_line_drops_its_comments(janela) -> None:
    janela._study_starting_position()
    _jogar(janela, "e2e4")
    janela.study_comment_after_edit.setPlainText("some com o lance")
    janela.study_panel._reset()
    assert janela.study_positions[0].move_comments == {}


PGN = (
    '[Event "WCh"]\n[White "Kasparov"]\n[Black "Karpov"]\n[Result "1-0"]\n\n'
    "{ raiz } 1. e4 { centro } e5 ( { ou } 1... c5 { siciliana } ) 2. Nf3 { cavalo } 1-0\n"
)


def test_imported_comments_show_up_and_never_double(janela, monkeypatch, tmp_path) -> None:
    janela._study_starting_position()
    _importar(janela, monkeypatch, tmp_path, PGN.encode())
    assert janela.study_comment_after_edit.toPlainText() == "cavalo"

    janela._study_starting_position()
    for linha in (0, 1, 0):
        janela.study_positions_list.setCurrentRow(linha)

    pgn = janela.study_positions[0].pgn
    for texto in ("raiz", "centro", "ou", "siciliana", "cavalo"):
        assert pgn.count(f" {texto} ") == 1, pgn


def test_an_imported_game_keeps_its_players_and_result(janela, monkeypatch, tmp_path) -> None:
    janela._study_starting_position()
    _importar(janela, monkeypatch, tmp_path, PGN.encode())
    pgn = janela._study_export_pgn()
    for tag in ('[Event "WCh"]', '[White "Kasparov"]', '[Black "Karpov"]', '[Result "1-0"]'):
        assert tag in pgn


def test_a_comment_that_lives_only_in_an_old_pgn_is_not_lost(janela) -> None:
    """Projeto antigo: o comentário da variante nunca saiu do texto do PGN."""
    antiga = _posicao("raiz", fen=chess.STARTING_BOARD_FEN, pgn=PGN)
    antiga.move_comments["1"] = {"before": "", "after": "centro"}
    janela.study_positions.append(antiga)
    janela._refresh_study_positions_list()
    janela.study_positions_list.setCurrentRow(0)
    assert antiga.move_comments == {
        "0": {"before": "raiz", "after": ""},
        "e2e4": {"before": "", "after": "centro"},
        "e2e4|e7e5|g1f3": {"before": "", "after": "cavalo"},
        "e2e4|c7c5": {"before": "ou", "after": "siciliana"},
    }


def test_only_the_commented_move_is_starred(janela) -> None:
    """A variante no mesmo lance ganhava a estrela da linha principal."""
    janela._study_starting_position()
    _jogar(janela, "e2e4", "e7e5")
    janela.study_comment_after_edit.setPlainText("so aqui")
    janela.study_panel._undo()
    _jogar(janela, "c7c5")
    tree = janela.study_panel.moves_tree
    assert tree.topLevelItem(1).text(1) == "e5 *"
    assert tree.topLevelItem(0).child(0).text(1) == "c5"


# -- importar --------------------------------------------------------------


@pytest.mark.parametrize("texto", ["", "isto nao e PGN", "1. e4 e5 2. Ke4 *"])
def test_what_is_not_a_game_is_refused(texto) -> None:
    with pytest.raises(ValueError):
        validate_pgn(texto)


@pytest.mark.parametrize("texto", ["*", "1. e4 *", '[White "X"]\n\n*', "\ufeff" + PGN])
def test_a_real_pgn_is_accepted(texto) -> None:
    validate_pgn(texto)


def test_a_refused_file_leaves_the_line_alone(janela, monkeypatch, tmp_path, no_modals) -> None:
    janela._study_starting_position()
    _jogar(janela, "e2e4")
    _importar(janela, monkeypatch, tmp_path, b"isto nao e PGN")
    assert no_modals and "1. e4" in janela.study_positions[0].pgn


def test_a_latin1_pgn_keeps_its_accents(janela, monkeypatch, tmp_path) -> None:
    """O padrão PGN é ISO-8859-1; lido como UTF-8 cada acento virava U+FFFD."""
    janela._study_starting_position()
    _importar(janela, monkeypatch, tmp_path, "1. e4 { posição } *".encode("latin-1"))
    assert janela.study_comment_after_edit.toPlainText() == "posição"


# -- partida inicial -------------------------------------------------------


def test_the_starting_position_can_castle_every_time(janela) -> None:
    for _ in range(2):
        janela._study_starting_position()
        assert janela.study_panel.study_board.start_fen() == chess.STARTING_FEN


def test_comments_are_keyed_by_path_in_variations_too() -> None:
    assert StudyGame().load_pgn("1. e4 ( { ou } 1. d4 { dama } ) e5 *") == {
        "d2d4": {"before": "ou", "after": "dama"}
    }
