"""Comandos de menu e de lista que ninguém exercitava (§61).

Cada um é chamado como o usuário o chama: com um livro aberto, respondendo ao diálogo
de arquivo e olhando o que ficou no disco, na página ou na barra de status.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from conftest import DIAGRAM_RECT, PAGE_HEIGHT, PAGE_WIDTH, SECOND_DIAGRAM_RECT, make_pdf

fitz = pytest.importorskip("fitz")
QtCore = pytest.importorskip("PySide6.QtCore")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

FEN = "8/8/8/4k3/8/8/4K3/8"
OTHER = "8/8/8/3qk3/8/8/4K3/8"


@pytest.fixture
def window(main_window, tmp_path, no_modals):
    main_window._open_pdf(str(make_pdf(tmp_path / "book.pdf", pages=3)), clear_ops=True)
    return main_window


@pytest.fixture
def pick_file(monkeypatch):
    """Responde aos diálogos de arquivo, na ordem dada; "" é o `Cancelar`."""

    def _answer(*paths):
        answers = [(str(path), "") for path in paths]
        for name in ("getOpenFileName", "getSaveFileName"):
            monkeypatch.setattr(
                QtWidgets.QFileDialog, name, staticmethod(lambda *a, **k: answers.pop(0))
            )
        monkeypatch.setattr(
            QtWidgets.QFileDialog,
            "getExistingDirectory",
            staticmethod(lambda *a, **k: answers.pop(0)[0]),
        )

    return _answer


def _select(window, rect=DIAGRAM_RECT):
    window.page_widget.set_selection_rect(
        window.pdf_service.pdf_rect_to_image_rect(
            window.current_page, rect, window.current_render.matrix
        )
    )


def _add_operation(window, rect=DIAGRAM_RECT, fen=FEN):
    _select(window, rect)
    window.board_editor.set_piece_placement(fen)
    window.btn_add.click()


def _add_eraser(window, rect=SECOND_DIAGRAM_RECT):
    _select(window, rect)
    window.btn_add_eraser.click()


def _center(window, rect):
    x0, y0, x1, y1 = window.pdf_service.pdf_rect_to_image_rect(
        window.current_page, rect, window.current_render.matrix
    )
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)


# ---------------------------------------------------------------------------
# Projeto: salvar, carregar, comparar
# ---------------------------------------------------------------------------


def test_a_saved_project_comes_back_whole(window, tmp_path, pick_file) -> None:
    _add_operation(window)
    _add_eraser(window)
    project = tmp_path / "meu.json"

    pick_file(project)
    window._save_project_dialog()
    assert window.project_path == str(project)
    assert window._autosave_dirty is False

    window.operations.clear()
    window.erase_operations.clear()
    pick_file(project)
    window._load_project_dialog()

    assert [op.fen for op in window.operations] == [FEN]
    assert len(window.erase_operations) == 1


def test_canceling_the_save_dialog_keeps_the_work_pending(window, pick_file) -> None:
    _add_operation(window)
    pick_file("")
    window._save_project_dialog()
    assert window._autosave_dirty is True


def test_a_failed_save_is_reported_and_keeps_the_work_pending(
    window, tmp_path, pick_file, no_modals
) -> None:
    _add_operation(window)
    folder = tmp_path / "pasta.json"
    folder.mkdir()
    pick_file(folder)
    window._save_project_dialog()
    assert no_modals[-1][0] == "Erro ao salvar projeto"
    assert window._autosave_dirty is True


@pytest.mark.parametrize(
    "change, title",
    [
        (lambda data: data.update(schema_version=9999), "Projeto de versão mais nova"),
        (lambda data: data.update(source_pdf="nao-existe.pdf"), "PDF não encontrado"),
        (lambda data: data.update(source_pdf=__file__), "Erro ao carregar projeto"),
    ],
)
def test_a_project_that_cannot_open_leaves_the_current_book_alone(
    window, tmp_path, pick_file, no_modals, change, title
) -> None:
    _add_operation(window)
    good, bad = tmp_path / "bom.json", tmp_path / "ruim.json"
    pick_file(good)
    window._save_project_dialog()
    data = json.loads(good.read_text(encoding="utf-8"))
    change(data)
    bad.write_text(json.dumps(data), encoding="utf-8")

    pick_file(bad)
    window._load_project_dialog()

    assert no_modals[-1][0] == title
    assert window.project_path == str(good)
    assert [op.fen for op in window.operations] == [FEN]
    assert Path(window.current_pdf_path).name == "book.pdf"


def test_a_project_whose_book_changed_opens_with_a_warning(
    window, tmp_path, pick_file, no_modals
) -> None:
    _add_operation(window)
    project = tmp_path / "meu.json"
    pick_file(project)
    window._save_project_dialog()
    data = json.loads(project.read_text(encoding="utf-8"))
    data["source_pdf_fingerprint"]["sha256"] = "0" * 64
    project.write_text(json.dumps(data), encoding="utf-8")

    pick_file(project)
    window._load_project_dialog()

    assert ("Aviso de integridade") in [title for title, _text in no_modals]
    assert len(window.operations) == 1


def test_comparing_two_projects_shows_the_difference(window, tmp_path, pick_file, monkeypatch) -> None:
    before, after = tmp_path / "antes.json", tmp_path / "depois.json"
    _add_operation(window)
    pick_file(before)
    window._save_project_dialog()
    _add_operation(window, SECOND_DIAGRAM_RECT, OTHER)
    pick_file(after)
    window._save_project_dialog()

    shown = []
    monkeypatch.setattr(window, "_show_project_diff", lambda diff, *paths: shown.append(diff))
    pick_file(before, after)
    window._compare_projects_dialog()
    assert len(shown[0].added) == 1

    pick_file(before, __file__)
    window._compare_projects_dialog()
    assert len(shown) == 1


# ---------------------------------------------------------------------------
# Lista de alterações
# ---------------------------------------------------------------------------


def test_double_clicking_a_change_goes_to_its_page(window) -> None:
    _add_operation(window)
    window.page_spin.setValue(2)
    _add_eraser(window)

    window._select_change("operation", 0)
    window._on_change_double_clicked(window.changes_list.currentItem())
    assert window.current_page == 0

    window._select_change("eraser", 0)
    window._on_change_double_clicked(window.changes_list.currentItem())
    assert window.current_page == 1
    assert window.page_widget.selection_rect() is not None


def test_removing_the_selected_change_removes_only_it(window) -> None:
    _add_operation(window)
    _add_eraser(window)
    _add_eraser(window, (300.0, 90.0, 380.0, 200.0))

    window._select_change("eraser", 0)
    window.btn_remove.click()
    assert [round(op.rect_pdf[0]) for op in window.erase_operations] == [300]
    assert len(window.operations) == 1

    window._select_change("operation", 0)
    window.btn_remove.click()
    assert window.operations == []
    assert len(window.erase_operations) == 1


def test_clearing_the_changes_can_be_undone(window) -> None:
    _add_operation(window)
    _add_eraser(window)
    window.btn_clear.click()
    assert (window.operations, window.erase_operations) == ([], [])
    window.act_undo.trigger()
    assert (len(window.operations), len(window.erase_operations)) == (1, 1)


def test_clicking_a_replacement_on_the_page_loads_its_position(window) -> None:
    _add_operation(window)
    _add_operation(window, SECOND_DIAGRAM_RECT, OTHER)
    window._on_page_clicked(_center(window, DIAGRAM_RECT))
    assert window.board_editor.piece_placement() == FEN
    window._on_page_clicked(_center(window, SECOND_DIAGRAM_RECT))
    assert window.board_editor.piece_placement() == OTHER


@pytest.mark.parametrize(
    "prepare, title",
    [
        (lambda w: w.page_widget.clear_selection(), "Sem seleção"),
        (lambda w: (_select(w), w.fen_edit.setText("isto não é FEN")), "FEN inválida"),
    ],
)
def test_adding_without_what_it_needs_says_what_is_missing(window, no_modals, prepare, title) -> None:
    prepare(window)
    window._add_operation()
    assert no_modals[-1][0] == title
    assert window.operations == []


# ---------------------------------------------------------------------------
# Reconhecer a página
# ---------------------------------------------------------------------------


class _Engine:
    def __init__(self, *fens) -> None:
        from chess_pdf_editor.types import OcrBoardResult

        self.results = [
            OcrBoardResult(
                fen=fen,
                xc=(rect[0] + rect[2]) / 2 / PAGE_WIDTH,
                yc=(rect[1] + rect[3]) / 2 / PAGE_HEIGHT,
                width=(rect[2] - rect[0]) / PAGE_WIDTH,
                height=(rect[3] - rect[1]) / PAGE_HEIGHT,
                confidence=0.9,
            )
            for fen, rect in zip(fens, (DIAGRAM_RECT, SECOND_DIAGRAM_RECT))
        ]

    def predict(self, image_png, filename="", assume_whole_image=False):
        from chess_pdf_editor.types import OcrPrediction

        return OcrPrediction(request_id="", status=200, message=None, results=self.results)


@pytest.mark.parametrize("auto_apply", [True, False])
def test_recognizing_the_page_fills_the_right_list(window, monkeypatch, auto_apply) -> None:
    monkeypatch.setattr(window, "_make_engine", lambda: _Engine(FEN, OTHER))
    window.auto_apply_check.setChecked(auto_apply)
    window._recognize_current_page()

    filled, empty = window.operations, window.candidates
    if not auto_apply:
        filled, empty = empty, filled
    assert [op.fen for op in filled] == [FEN, OTHER]
    assert empty == []
    assert filled[0].rect_pdf == pytest.approx(DIAGRAM_RECT, abs=1.0)
    assert window.board_editor.piece_placement() == FEN


def test_recognizing_the_page_twice_does_not_duplicate(window, monkeypatch) -> None:
    monkeypatch.setattr(window, "_make_engine", lambda: _Engine(FEN, "lixo"))
    window.auto_apply_check.setChecked(True)
    window._recognize_current_page()
    window._recognize_current_page()
    assert len(window.operations) == 1
    assert "aplicadas=0, ignoradas=2" in window.statusBar().currentMessage()


@pytest.mark.parametrize("error, title", [("RecognitionError", "Falha OCR"), ("OSError", "Erro OCR")])
def test_a_failed_page_recognition_reports_and_restores_the_cursor(
    window, monkeypatch, no_modals, error, title
) -> None:
    from chess_pdf_editor.recognition import RecognitionError

    exc = {"RecognitionError": RecognitionError, "OSError": OSError}[error]

    def _boom(*_a, **_k):
        raise exc("sem serviço")

    engine = _Engine()
    engine.predict = _boom
    monkeypatch.setattr(window, "_make_engine", lambda: engine)
    window._recognize_current_page()
    assert no_modals[-1] == (title, "sem serviço")
    assert QtWidgets.QApplication.overrideCursor() is None


def test_a_page_without_boards_says_so(window, monkeypatch, no_modals) -> None:
    monkeypatch.setattr(window, "_make_engine", lambda: _Engine())
    window._recognize_current_page()
    assert "Nenhum tabuleiro" in no_modals[-1][1]


# ---------------------------------------------------------------------------
# Outros arquivos
# ---------------------------------------------------------------------------


def test_training_samples_are_written_where_asked(window, tmp_path, pick_file, no_modals) -> None:
    window._export_training_samples_dialog()
    assert "Não há substituições" in no_modals[-1][1]

    _add_operation(window)
    pick_file(tmp_path / "dataset")
    window._export_training_samples_dialog()
    assert (tmp_path / "dataset" / "labels.csv").is_file()
    assert "1 diagrama(s)" in window.statusBar().currentMessage()


def test_the_report_gets_the_missing_extension(window, tmp_path, pick_file) -> None:
    _add_operation(window)
    pick_file(tmp_path / "relatorio")
    window._export_report_dialog()
    assert (tmp_path / "relatorio.csv").is_file()


def test_an_invalid_font_is_refused_and_a_valid_one_is_remembered(
    window, tmp_path, pick_file, no_modals, monkeypatch
) -> None:
    monkeypatch.setenv("CHESS_MERIDA_FONT", "")
    wrong, font = tmp_path / "fonte.txt", tmp_path / "fonte.ttf"
    wrong.touch()
    font.touch()

    for refused in (wrong, tmp_path / "sumiu.ttf"):
        pick_file(refused)
        window._select_merida_font()
        assert no_modals[-1][0] == "Fonte inválida"
    assert not window.settings.value("merida_font_path", "", str)

    pick_file(font)
    window._select_merida_font()
    assert Path(window.settings.value("merida_font_path", "", str)) == font.resolve()


def test_the_pdf_text_goes_to_the_study_comment(window, no_modals) -> None:
    window._set_mode("study")
    _select(window)
    window._study_selection()
    assert window.study_positions

    _select(window, (60.0, 70.0, 260.0, 110.0))
    window._copy_pdf_text_to_study_comment("after")
    assert "Pagina 1" in window.study_comment_after_edit.toPlainText()

    window.page_widget.clear_selection()
    window._copy_pdf_text_to_study_comment("after")
    assert no_modals[-1][0] == "Texto do PDF"


# ---------------------------------------------------------------------------
# Auto-teste do pacote e log
# ---------------------------------------------------------------------------


def test_the_self_test_reports_a_missing_classifier(qapp, monkeypatch, capsys) -> None:
    from chess_pdf_editor import app

    monkeypatch.setenv("CHESS_PDF_EDITOR_AUTOSAVE_DIR", "restaurado-no-fim")
    monkeypatch.setattr(app.local_ocr, "default_model_path", lambda *_a: None)
    monkeypatch.setattr(app.local_ocr, "dependencies_available", lambda: True)
    assert app.self_test() == 1
    out = capsys.readouterr()
    assert "classificador não encontrado" in out.err
    assert "janela construída" in out.out


def test_the_light_self_test_refuses_a_bundle_with_the_engine(qapp, monkeypatch, capsys) -> None:
    from chess_pdf_editor import app, resources

    monkeypatch.setenv("CHESS_PDF_EDITOR_AUTOSAVE_DIR", "restaurado-no-fim")
    monkeypatch.setattr(resources, "is_light_build", lambda: True)
    monkeypatch.setattr(app.local_ocr, "dependencies_available", lambda: True)
    assert app.self_test() == 1
    assert "exclusão do .spec não pegou" in capsys.readouterr().err


@pytest.fixture
def clean_logging(monkeypatch):
    from chess_pdf_editor import logging_config

    logger = logging.getLogger(logging_config.LOGGER_NAME)
    before = (list(logger.handlers), logger.level, logger.propagate)
    logger.handlers = []
    monkeypatch.setattr(logging_config, "_configured", False)
    monkeypatch.setattr(logging_config, "_log_file_path", None)
    yield logging_config
    for handler in logger.handlers:
        handler.close()
    logger.handlers, level, logger.propagate = before[0], before[1], before[2]
    logger.setLevel(level)


def test_the_log_goes_to_the_chosen_folder_once(clean_logging, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(clean_logging.LOG_DIR_ENV_VAR, str(tmp_path / "logs"))
    logger = clean_logging.setup_logging(to_stderr=False)
    clean_logging.setup_logging(to_stderr=False)
    logger.info("linha única")
    text = clean_logging.log_file_path().read_text(encoding="utf-8")
    assert clean_logging.log_file_path().parent == tmp_path / "logs"
    assert text.count("linha única") == 1


def test_a_folder_that_cannot_be_written_does_not_stop_the_app(clean_logging, tmp_path) -> None:
    blocked = tmp_path / "arquivo"
    blocked.touch()
    logger = clean_logging.setup_logging(log_dir=blocked / "logs", to_stderr=False)
    logger.info("sem destino")
    assert clean_logging.log_file_path() is None


@pytest.mark.parametrize(
    "raw, level", [("", logging.INFO), ("debug", logging.DEBUG), ("30", 30), ("xyz", logging.INFO)]
)
def test_the_log_level_comes_from_the_environment(clean_logging, tmp_path, monkeypatch, raw, level) -> None:
    monkeypatch.setenv(clean_logging.LOG_LEVEL_ENV_VAR, raw)
    assert clean_logging.setup_logging(log_dir=tmp_path, to_stderr=False).level == level


def test_the_app_folder_follows_the_platform(monkeypatch, tmp_path) -> None:
    from chess_pdf_editor.logging_config import app_state_dir

    monkeypatch.delenv("UM_OVERRIDE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert app_state_dir("UM_OVERRIDE", "x") == tmp_path / "local" / "ChessPdfEditor" / "x"
    monkeypatch.setenv("LOCALAPPDATA", "")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert app_state_dir("UM_OVERRIDE", "x") == tmp_path / "xdg" / "ChessPdfEditor" / "x"
    monkeypatch.setenv("UM_OVERRIDE", str(tmp_path / "meu"))
    assert app_state_dir("UM_OVERRIDE", "x") == tmp_path / "meu"


# ---------------------------------------------------------------------------
# Clique no modo Estudo, exportação automática e pasta sugerida
# ---------------------------------------------------------------------------


def test_in_study_mode_a_click_opens_the_diagram_under_it(window) -> None:
    _add_operation(window)
    window._set_mode("study")
    window._on_page_clicked(_center(window, DIAGRAM_RECT))
    assert window.study_panel.study_board.current_fen().split()[0] == FEN

    # Fora do modo Estudo o mesmo clique edita, e não mexe na linha em estudo.
    window.study_panel.load_piece_placement(OTHER)
    window._set_mode("edit")
    window._on_page_clicked(_center(window, DIAGRAM_RECT))
    assert window.study_panel.study_board.current_fen().split()[0] == OTHER


def test_the_automatic_export_does_not_overwrite_without_a_yes(window, tmp_path, monkeypatch) -> None:
    _add_operation(window)
    target = tmp_path / "book_hq.pdf"
    target.write_bytes(b"de ontem")
    monkeypatch.setattr(
        QtWidgets.QMessageBox, "question", staticmethod(lambda *a, **k: QtWidgets.QMessageBox.No)
    )
    window._save_output_pdf(auto_save_path=str(target))
    assert window._export_worker is None
    assert target.read_bytes() == b"de ontem"


def test_the_open_dialog_starts_where_the_last_book_was(window, tmp_path) -> None:
    window.settings.setValue("last_pdf_dir", str(tmp_path / "apagada"))
    window.settings.setValue("last_pdf_path", str(tmp_path / "book.pdf"))
    assert window._last_pdf_dialog_dir() == str(tmp_path)
    window.settings.setValue("last_pdf_path", str(tmp_path / "apagada" / "book.pdf"))
    assert window._last_pdf_dialog_dir() == ""
