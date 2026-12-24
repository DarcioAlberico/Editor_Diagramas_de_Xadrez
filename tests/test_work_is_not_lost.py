"""O trabalho que o app promete guardar, nas saídas que ninguém exercitava (§61).

O README diz que "conta como trabalho pendente tudo o que o projeto guarda" e que o
app salva "ao fechar a janela". Cada teste daqui é um caminho em que uma das duas
frases era falsa.
"""
from __future__ import annotations

import threading
from dataclasses import replace

import pytest

from conftest import DIAGRAM_RECT, SECOND_DIAGRAM_RECT, make_pdf, process_until

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from chess_pdf_editor.autosave import autosave_path_for_pdf  # noqa: E402
from chess_pdf_editor.project_state import load_project_state  # noqa: E402
from chess_pdf_editor.types import OverlayOperation  # noqa: E402

FEN = "8/8/8/4k3/8/8/4K3/8"
FEN_CORRIGIDA = "8/8/8/3qk3/8/8/4K3/8"


def _operacao(**campos) -> OverlayOperation:
    return OverlayOperation(**{"page_num": 0, "rect_pdf": DIAGRAM_RECT, "fen": FEN, **campos})


def _com_operacoes(window, pdf, *operacoes) -> None:
    """Livro aberto com substituições já salvas: nada pendente, nada a desfazer."""
    window._open_pdf(str(pdf), clear_ops=True)
    window.operations.extend(operacoes or [_operacao()])
    window._refresh_operations_list()
    window._reset_history()
    window._select_change("operation", 0)
    window._autosave_dirty = False


@pytest.fixture
def livro(main_window, tmp_path):
    pdf = make_pdf(tmp_path / "livro.pdf")
    _com_operacoes(main_window, pdf)
    return pdf


def _autosave(pdf):
    return load_project_state(str(autosave_path_for_pdf(str(pdf))))


# -- etiquetas da aba FEN --------------------------------------------------


def test_the_side_to_move_survives_closing_the_window(main_window, livro) -> None:
    main_window.fen_side_combo.setCurrentIndex(1)
    main_window.close()
    assert _autosave(livro).operations[0].side_to_move == "b"


def test_the_side_to_move_can_be_undone(main_window, livro) -> None:
    main_window.fen_side_combo.setCurrentIndex(1)
    main_window._undo_change()
    assert main_window.operations[0].side_to_move == "w"


def test_the_legality_warning_follows_the_side_to_move(main_window, livro) -> None:
    """Rei branco em xeque: impossível com as pretas a jogar, normal com as brancas."""
    main_window.operations[0].fen = "4k3/8/8/8/8/8/4r3/4K3"
    main_window._focus_operation(0)
    antes = main_window.warnings.text()
    main_window.fen_side_combo.setCurrentIndex(1)
    assert main_window.warnings.text() != antes


def test_a_move_number_from_the_navigator_is_not_clipped(main_window, tmp_path) -> None:
    """O navegador aceita até 9999; a aba FEN não pode regravar 500 por cima."""
    _com_operacoes(main_window, make_pdf(tmp_path / "l.pdf"), _operacao(fullmove_number=612))
    main_window.fen_side_combo.setCurrentIndex(1)
    assert main_window.operations[0].fullmove_number == 612


# -- fechar no meio de uma edição ------------------------------------------


def test_closing_right_after_a_style_change_saves_it(main_window, livro) -> None:
    main_window.op_border_spin.setValue(2.0)
    main_window.close()
    assert _autosave(livro).operations[0].border_width_pt == pytest.approx(2.0)


def test_closing_saves_the_edit_pending_in_the_navigator(main_window, livro) -> None:
    main_window._open_navigator()
    main_window.navigator_dialog.move_spin.setValue(37)
    main_window.close()
    assert _autosave(livro).operations[0].fullmove_number == 37


def test_undo_right_after_a_style_change_undoes_the_style(main_window, livro) -> None:
    """E não a ação anterior, que é o que o commit atrasado fazia acontecer."""
    main_window.operations.append(_operacao(rect_pdf=SECOND_DIAGRAM_RECT))
    main_window._refresh_operations_list()
    main_window._commit_history("adicionar substituição")

    main_window.op_border_spin.setValue(2.0)
    main_window._undo_change()

    assert len(main_window.operations) == 2, "desfez a adição em vez do estilo"
    assert main_window.operations[0].border_width_pt == pytest.approx(0.0)


# -- trocar de livro -------------------------------------------------------


def test_opening_another_book_saves_the_previous_one(main_window, livro, tmp_path) -> None:
    main_window.fen_edit.setText(FEN)
    main_window.operations.append(_operacao(rect_pdf=SECOND_DIAGRAM_RECT))
    main_window._commit_history("adicionar substituição")
    main_window._open_pdf(str(make_pdf(tmp_path / "outro.pdf")), clear_ops=True)
    assert len(_autosave(livro).operations) == 2


def test_loading_a_project_saves_the_previous_book(main_window, livro, tmp_path) -> None:
    from chess_pdf_editor.autosave import write_project_atomically

    projeto = tmp_path / "projeto.json"
    outro = make_pdf(tmp_path / "outro.pdf")
    estado = replace(main_window._current_project_state(), source_pdf=str(outro), operations=[])
    write_project_atomically(str(projeto), estado)

    main_window.operations.append(_operacao(rect_pdf=SECOND_DIAGRAM_RECT))
    main_window._commit_history("adicionar substituição")
    assert main_window._load_project_from_path(str(projeto), show_dialogs=False)
    assert main_window.operations == []
    assert len(_autosave(livro).operations) == 2


def _reabrir_pelo_dialogo(window, monkeypatch, pdf) -> None:
    monkeypatch.setattr(
        QtWidgets.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(pdf), ""))
    )
    window._open_pdf_dialog()


def test_reopening_a_book_offers_its_autosave(
    main_window, livro, tmp_path, monkeypatch, no_modals
) -> None:
    """Sem a oferta, a primeira edição gravaria um projeto vazio por cima do antigo."""
    main_window._mark_project_dirty()
    main_window._open_pdf(str(make_pdf(tmp_path / "outro.pdf")), clear_ops=True)

    _reabrir_pelo_dialogo(main_window, monkeypatch, livro)

    assert len(no_modals) == 1, "tinha de perguntar"
    assert len(main_window.operations) == 1
    assert main_window.current_pdf_path == str(livro)


def test_declining_the_autosave_opens_the_book_clean(
    main_window, livro, tmp_path, monkeypatch
) -> None:
    main_window._mark_project_dirty()
    main_window._open_pdf(str(make_pdf(tmp_path / "outro.pdf")), clear_ops=True)
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "question", staticmethod(lambda *a, **k: QtWidgets.QMessageBox.No)
    )
    _reabrir_pelo_dialogo(main_window, monkeypatch, livro)
    assert main_window.operations == []
    assert main_window.current_pdf_path == str(livro)


# -- opções que o projeto guarda -------------------------------------------


@pytest.mark.parametrize("campo", ["include_lichess_link", "erase_coordinates"])
def test_a_project_option_counts_as_pending_work(main_window, livro, campo) -> None:
    caixa = getattr(main_window, f"{campo}_check")
    novo = not caixa.isChecked()
    caixa.setChecked(novo)
    main_window.close()
    assert getattr(_autosave(livro), campo) is novo


# -- aplicar um candidato --------------------------------------------------


def _com_candidato(window, tmp_path, **campos) -> OverlayOperation:
    window._open_pdf(str(make_pdf(tmp_path / "livro.pdf")), clear_ops=True)
    candidato = _operacao(source="ocr-auto-candidato", confidence=0.42, **campos)
    window.candidates.append(candidato)
    window._refresh_candidates_list()
    window._focus_candidate(0)
    return candidato


def test_applying_an_untouched_candidate_keeps_where_it_came_from(main_window, tmp_path) -> None:
    _com_candidato(main_window, tmp_path, include_lichess_link=False)
    main_window._apply_selected_candidate()
    (aplicada,) = main_window.operations
    assert aplicada.source == "ocr-auto-candidato"
    assert aplicada.confidence == pytest.approx(0.42)
    assert aplicada.include_lichess_link is False


def test_a_candidate_corrected_by_hand_is_manual(main_window, tmp_path) -> None:
    """Mesma regra do `_add_operation` (§59.17.2): posição mexida é de humano."""
    _com_candidato(main_window, tmp_path, include_lichess_link=False)
    main_window.board_editor.set_piece_placement(FEN_CORRIGIDA)
    main_window._apply_selected_candidate()
    (aplicada,) = main_window.operations
    assert (aplicada.fen, aplicada.source, aplicada.confidence) == (FEN_CORRIGIDA, "manual", None)
    assert aplicada.include_lichess_link is False


# -- janelas que guardam referência ----------------------------------------


def test_applying_all_candidates_keeps_the_navigator_on_the_live_lists(
    main_window, tmp_path, no_modals
) -> None:
    _com_candidato(main_window, tmp_path)
    main_window.candidates.append(_operacao(rect_pdf=SECOND_DIAGRAM_RECT, confidence=0.99))
    main_window.candidates_only_uncertain.setChecked(True)
    main_window._refresh_candidates_list()
    main_window._open_navigator()
    main_window._open_gallery()

    main_window._apply_all_candidates()

    for janela in (main_window.navigator_dialog, main_window.gallery_dialog):
        assert janela._candidates is main_window.candidates
        assert len(janela._items) == 2


# -- prévia ----------------------------------------------------------------


def test_the_draft_preview_follows_the_border_even_with_nothing_selected(
    main_window, livro
) -> None:
    main_window.apply_style_all_check.setChecked(False)
    main_window._set_current_operation(None)
    main_window._preview_timer.stop()
    main_window.op_border_spin.setValue(3.0)
    assert main_window._preview_timer.isActive()


def test_the_draft_preview_respects_the_link_of_the_diagram_being_edited(
    main_window, tmp_path
) -> None:
    """O rascunho esconde a substituição salva; tem de falar por ela inteira."""
    _com_operacoes(
        main_window, make_pdf(tmp_path / "l.pdf"), _operacao(include_lichess_link=False)
    )
    main_window._focus_operation(0)
    (rascunho,), _apagamentos, _draft = main_window._preview_operations()
    assert rascunho.include_lichess_link is False


# -- corrigir um diagrama que já está na lista -----------------------------


def test_correcting_a_saved_diagram_replaces_it(main_window, tmp_path) -> None:
    """A prévia mostrava um diagrama e a lista passava a ter dois no mesmo lugar."""
    _com_operacoes(
        main_window,
        make_pdf(tmp_path / "l.pdf"),
        _operacao(include_lichess_link=False, source="ocr", confidence=0.9),
        _operacao(rect_pdf=SECOND_DIAGRAM_RECT),
    )
    main_window._focus_operation(0)
    main_window.board_editor.set_piece_placement(FEN_CORRIGIDA)
    main_window._add_operation()

    assert [op.fen for op in main_window.operations] == [FEN_CORRIGIDA, FEN]
    corrigida = main_window.operations[0]
    assert (corrigida.source, corrigida.confidence) == ("manual", None)
    assert corrigida.include_lichess_link is False
    main_window._undo_change()
    assert main_window.operations[0].fen == FEN


def test_a_saved_diagram_does_not_inherit_the_last_reading(main_window, livro) -> None:
    """O furo que a §59.17.2 deixou: focar um diagrama ancora a posição nele."""
    from chess_pdf_editor.types import OcrBoardResult

    main_window._last_ocr_result = OcrBoardResult(FEN_CORRIGIDA, 0.5, 0.5, 1, 1, confidence=0.13)
    main_window._focus_operation(0)
    main_window._add_operation()
    (op,) = main_window.operations
    assert (op.source, op.confidence) == ("manual", None)


# -- lote de reconhecimento ------------------------------------------------


def test_a_running_batch_is_saved_by_the_autosave(
    main_window, qapp, tmp_path, monkeypatch, no_modals
) -> None:
    """Oito minutos de lote só contavam como trabalho pendente depois do último."""
    from test_app_workflow import _install_fake_batch_ocr

    pdf = make_pdf(tmp_path / "livro.pdf", pages=8)
    main_window._open_pdf(str(pdf), clear_ops=True)
    gate = threading.Event()
    _install_fake_batch_ocr(monkeypatch, gate=gate)
    main_window._recognize_full_pdf()
    assert process_until(qapp, lambda: main_window.candidates)
    assert main_window._ocr_worker is not None, "o lote já tinha acabado"
    main_window._on_autosave_timeout()
    assert _autosave(pdf).candidates
    main_window._cancel_batch_ocr()
    gate.set()
    assert process_until(qapp, lambda: main_window._ocr_worker is None)


# -- limites iguais em todas as janelas ------------------------------------


def test_every_window_accepts_the_same_padding_and_border(main_window, tmp_path) -> None:
    """Um campo mais estreito que o vizinho regrava o valor cortado."""
    from chess_pdf_editor.style_batch import StyleProposal

    _com_operacoes(main_window, make_pdf(tmp_path / "l.pdf"))
    main_window._apply_style_to_all(StyleProposal(35.0, 35.0, 35.0, 35.0, 12.0))
    assert main_window.pad_left_spin.value() == pytest.approx(35.0)

    main_window._open_navigator()
    main_window.navigator_dialog.move_spin.setValue(9)
    main_window.navigator_dialog.close()
    main_window._open_gallery()
    main_window.gallery_dialog.move_spin.setValue(10)
    assert main_window.operations[0].border_width_pt == pytest.approx(12.0)


def test_removing_a_diagram_does_not_shift_the_gallery_onto_its_neighbour(
    main_window, tmp_path
) -> None:
    _com_operacoes(
        main_window,
        make_pdf(tmp_path / "l.pdf"),
        _operacao(),
        _operacao(rect_pdf=SECOND_DIAGRAM_RECT),
    )
    main_window._open_gallery()
    main_window._remove_operation_at_index(0)
    assert len(main_window.gallery_dialog._items) == 1
    assert main_window.gallery_dialog._items[0].rect_pdf == SECOND_DIAGRAM_RECT


# -- o autosave que não foi aberto -----------------------------------------


def test_an_autosave_nobody_opened_is_set_aside_not_overwritten(
    main_window, livro, tmp_path
) -> None:
    main_window._mark_project_dirty()
    main_window._open_pdf(str(make_pdf(tmp_path / "outro.pdf")), clear_ops=True)
    main_window._open_pdf(str(livro), clear_ops=True)
    main_window._mark_project_dirty()
    main_window._autosave_now(quiet=True)

    anterior = autosave_path_for_pdf(str(livro)).with_suffix(".anterior.json")
    assert _autosave(livro).operations == []
    assert len(load_project_state(str(anterior)).operations) == 1


def test_the_next_session_reopens_the_last_book_not_the_last_project(
    main_window, livro, tmp_path
) -> None:
    main_window._mark_project_dirty()
    outro = make_pdf(tmp_path / "outro.pdf")
    main_window._open_pdf(str(outro), clear_ops=True)
    main_window.close()
    main_window._try_restore_last_session()
    assert main_window.current_pdf_path == str(outro.resolve())
