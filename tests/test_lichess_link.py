"""Posicionamento do rótulo Lichess no PDF exportado (§22.4).

O que estes testes protegem: o arquivo entregue ao usuário. A versão anterior
escrevia `Lichess` logo abaixo do diagrama sem olhar o que havia ali — e é
justamente onde o livro põe a legenda ("Diagrama 12", "as brancas jogam").
"""
from __future__ import annotations

from pathlib import Path

import pytest

fitz = pytest.importorskip("fitz")

from chess_pdf_editor.pdf_service import (  # noqa: E402
    LINK_TEXT,
    apply_operations_to_pdf,
)
from chess_pdf_editor.types import OverlayOperation  # noqa: E402

FEN = "8/8/8/4k3/8/8/4K3/8"
PAGE_W, PAGE_H = 420.0, 595.0
DIAGRAM = (100.0, 200.0, 260.0, 360.0)


def _make_pdf(path: Path, captions: dict[tuple[float, float], str] | None = None) -> Path:
    doc = fitz.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.draw_rect(fitz.Rect(*DIAGRAM), color=(0, 0, 0), fill=(0.6, 0.6, 0.6))
    for (x, y), text in (captions or {}).items():
        page.insert_text(fitz.Point(x, y), text, fontsize=9)
    doc.save(str(path))
    doc.close()
    return path


def _export(tmp_path: Path, source: Path, whiteout: bool = True) -> fitz.Document:
    out = tmp_path / "saida.pdf"
    apply_operations_to_pdf(
        str(source),
        str(out),
        [OverlayOperation(page_num=0, rect_pdf=DIAGRAM, fen=FEN)],
        whiteout=whiteout,
        include_lichess_link=True,
    )
    return fitz.open(str(out))


def _link_rects(page) -> list[fitz.Rect]:
    return [fitz.Rect(link["from"]) for link in page.get_links() if link.get("uri")]


def _label_count(page) -> int:
    return len(page.search_for(LINK_TEXT))


# ---------------------------------------------------------------------------
# Caminho normal
# ---------------------------------------------------------------------------


def test_the_label_goes_below_a_diagram_with_room(tmp_path: Path) -> None:
    doc = _export(tmp_path, _make_pdf(tmp_path / "livre.pdf"))
    try:
        page = doc[0]
        assert _label_count(page) == 1
        (rect,) = _link_rects(page)
        assert rect.y0 >= DIAGRAM[3], "o rótulo deveria ficar abaixo do diagrama"
    finally:
        doc.close()


def test_the_link_points_at_the_position(tmp_path: Path) -> None:
    doc = _export(tmp_path, _make_pdf(tmp_path / "livre.pdf"))
    try:
        uris = [link["uri"] for link in doc[0].get_links() if link.get("uri")]
        assert len(uris) == 1
        assert uris[0].startswith("https://lichess.org/analysis/")
        assert "4k3" in uris[0]
    finally:
        doc.close()


# ---------------------------------------------------------------------------
# Colisão com o texto do livro
# ---------------------------------------------------------------------------


# O rótulo sai centralizado sob o diagrama (x ~158..202). Uma legenda curta e
# alinhada à esquerda não encosta nele — e o teste que usasse uma passaria sem
# exercitar colisão nenhuma. Estas são largas o bastante para cruzar essa faixa.
CAPTION_BELOW = "Diagrama 12 - as brancas jogam e ganham"
CAPTION_ABOVE = "Capitulo 3 - finais de torre e o problema da oposicao"


def test_a_caption_below_pushes_the_label_above(tmp_path: Path) -> None:
    """O caso real: legenda logo abaixo do diagrama."""
    source = _make_pdf(tmp_path / "legenda.pdf", {(105.0, DIAGRAM[3] + 12.0): CAPTION_BELOW})
    doc = _export(tmp_path, source, whiteout=False)
    try:
        page = doc[0]
        assert _label_count(page) == 1, "o rótulo sumiu ou saiu duplicado"
        (rect,) = _link_rects(page)
        assert rect.y1 <= DIAGRAM[1], "o rótulo deveria ter subido para cima do diagrama"
        assert "brancas jogam" in page.get_text("text"), "a legenda do livro foi destruída"
    finally:
        doc.close()


def test_with_no_free_space_the_diagram_itself_becomes_the_link(tmp_path: Path) -> None:
    """Nada visível é escrito, mas o link continua existindo."""
    source = _make_pdf(
        tmp_path / "cercado.pdf",
        {
            (105.0, DIAGRAM[3] + 12.0): CAPTION_BELOW,
            (105.0, DIAGRAM[1] - 6.0): CAPTION_ABOVE,
        },
    )
    doc = _export(tmp_path, source, whiteout=False)
    try:
        page = doc[0]
        assert _label_count(page) == 0, "não podia ter escrito rótulo nenhum"
        (rect,) = _link_rects(page)
        assert rect.x0 == pytest.approx(DIAGRAM[0], abs=1.0)
        assert rect.y1 == pytest.approx(DIAGRAM[3], abs=1.0)
        texto = page.get_text("text")
        assert "brancas jogam" in texto
        assert "finais de torre" in texto
    finally:
        doc.close()


def test_text_erased_by_the_whiteout_does_not_block_the_label(tmp_path: Path) -> None:
    """A checagem roda depois das redações: o que o whiteout apagou não conta."""
    # Legenda dentro da margem que o whiteout limpa (padding padrão de 0,5 pt não
    # alcança, então usa-se um padding grande na própria operação).
    source = _make_pdf(tmp_path / "apagada.pdf", {(105.0, DIAGRAM[3] + 6.0): "legenda"})
    out = tmp_path / "saida.pdf"
    apply_operations_to_pdf(
        str(source),
        str(out),
        [
            OverlayOperation(
                page_num=0,
                rect_pdf=DIAGRAM,
                fen=FEN,
                whiteout_padding_bottom_pt=14.0,
            )
        ],
        whiteout=True,
        include_lichess_link=True,
    )
    doc = fitz.open(str(out))
    try:
        page = doc[0]
        assert "legenda" not in page.get_text("text"), "o whiteout deveria ter apagado"
        assert _label_count(page) == 1
        (rect,) = _link_rects(page)
        assert rect.y0 >= DIAGRAM[3], "com a área limpa, o rótulo volta para baixo"
    finally:
        doc.close()


def test_two_diagrams_on_one_page_do_not_stack_their_labels(tmp_path: Path) -> None:
    """O rótulo de uma operação conta como texto para a seguinte."""
    second = (100.0, 380.0, 260.0, 540.0)
    doc_in = fitz.open()
    page_in = doc_in.new_page(width=PAGE_W, height=PAGE_H)
    for rect in (DIAGRAM, second):
        page_in.draw_rect(fitz.Rect(*rect), color=(0, 0, 0), fill=(0.6, 0.6, 0.6))
    source = tmp_path / "dois.pdf"
    doc_in.save(str(source))
    doc_in.close()

    out = tmp_path / "saida.pdf"
    apply_operations_to_pdf(
        str(source),
        str(out),
        [
            OverlayOperation(page_num=0, rect_pdf=DIAGRAM, fen=FEN),
            OverlayOperation(page_num=0, rect_pdf=second, fen=FEN),
        ],
        whiteout=True,
        include_lichess_link=True,
    )
    doc = fitz.open(str(out))
    try:
        page = doc[0]
        rects = _link_rects(page)
        assert len(rects) == 2, "cada diagrama tem o seu link"
        assert not (rects[0] & rects[1]).get_area(), "os dois rótulos se sobrepuseram"
    finally:
        doc.close()


def test_disabling_the_link_writes_nothing(tmp_path: Path) -> None:
    source = _make_pdf(tmp_path / "livre.pdf")
    out = tmp_path / "saida.pdf"
    apply_operations_to_pdf(
        str(source),
        str(out),
        [OverlayOperation(page_num=0, rect_pdf=DIAGRAM, fen=FEN)],
        include_lichess_link=False,
    )
    doc = fitz.open(str(out))
    try:
        assert _link_rects(doc[0]) == []
        assert _label_count(doc[0]) == 0
    finally:
        doc.close()


# ---------------------------------------------------------------------------
# Uma URL so, e um limiar so (§59.11)
# ---------------------------------------------------------------------------


def test_the_link_in_the_panel_is_the_link_in_the_pdf(main_window, tmp_path, no_modals) -> None:
    """Havia duas implementacoes da URL, com codificadores diferentes.

    Elas concordavam — conferido — e concordar nao era o ponto: o link que a
    interface mostra tem de ser, caractere a caractere, o que vai para dentro do PDF
    exportado. Duas funcoes escritas parecidas nao garantem isso.
    """
    from chess_pdf_editor.pdf_service import operation_lichess_url

    main_window._open_pdf(str(_make_pdf(tmp_path / "livro.pdf")), clear_ops=True)
    op = OverlayOperation(
        page_num=0,
        rect_pdf=DIAGRAM,
        fen=FEN,
        side_to_move="b",
        fullmove_number=37,
    )
    main_window.operations.append(op)
    main_window._refresh_operations_list()
    main_window._set_current_operation(0)

    esperado = operation_lichess_url(op)
    assert esperado in main_window.lichess_link_label.text()
    assert main_window.lichess_link_label.toolTip() == f"{FEN} b - - 0 37"


def test_the_status_label_follows_the_threshold_constant(main_window, monkeypatch) -> None:
    """A frase promete um numero ao usuario; escrito a mao, ele mente em silencio."""
    from chess_pdf_editor import app as app_module
    from chess_pdf_editor.recognition import ENGINE_HYBRID

    monkeypatch.setattr(app_module, "REINFORCE_BELOW_CONFIDENCE", 0.65)
    main_window.engine_combo.setCurrentIndex(main_window.engine_combo.findData(ENGINE_HYBRID))
    main_window._update_engine_status_label()

    texto = main_window.engine_status_label.text()
    if "indisponível" in texto:
        pytest.skip("sem motor local: o rotulo mostra a indisponibilidade, nao o limiar")
    assert "0,65" in texto, f"o limiar nao veio da constante: {texto!r}"


# ---------------------------------------------------------------------------
# Diagramas empilhados e página girada (§61)
# ---------------------------------------------------------------------------


def test_the_label_never_lands_on_the_neighbour_board(tmp_path: Path) -> None:
    """Num livro com diagramas empilhados, "logo abaixo" é o tabuleiro seguinte — que
    não é texto, e por isso passava por espaço livre."""
    abaixo = (100.0, DIAGRAM[3] + 6.0, 260.0, DIAGRAM[3] + 166.0)
    out = tmp_path / "saida.pdf"
    apply_operations_to_pdf(
        str(_make_pdf(tmp_path / "empilhados.pdf")),
        str(out),
        [
            OverlayOperation(page_num=0, rect_pdf=DIAGRAM, fen=FEN),
            OverlayOperation(page_num=0, rect_pdf=abaixo, fen=FEN),
        ],
    )
    doc = fitz.open(str(out))
    try:
        assert _label_count(doc[0]) == 2
        for link in _link_rects(doc[0]):
            for board in (DIAGRAM, abaixo):
                assert (link & fitz.Rect(board)).is_empty
    finally:
        doc.close()


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_on_a_rotated_page_the_label_is_below_and_upright(tmp_path: Path, rotation: int) -> None:
    """Abaixo e em pé para quem lê, e não no espaço em que a página foi escrita."""
    source = tmp_path / "girada.pdf"
    doc_in = fitz.open()
    doc_in.new_page(width=PAGE_W, height=PAGE_H).set_rotation(rotation)
    doc_in.save(str(source))
    doc_in.close()
    board = (100.0, 100.0, 260.0, 260.0)
    out = tmp_path / "saida.pdf"
    apply_operations_to_pdf(
        str(source), str(out), [OverlayOperation(page_num=0, rect_pdf=board, fen=FEN)]
    )
    # Só a imagem diz o que o leitor vê: refaz a página sem rotação e procura o azul.
    doc = fitz.open(str(out))
    try:
        pixmap = doc[0].get_pixmap(matrix=fitz.Matrix(2, 2))
        blue = [
            (x / 2, y / 2)
            for y in range(pixmap.height)
            for x in range(pixmap.width)
            if pixmap.pixel(x, y)[2] > 200 and pixmap.pixel(x, y)[0] < 80
        ]
    finally:
        doc.close()
    xs, ys = [x for x, _ in blue], [y for _, y in blue]
    assert min(ys) > board[3] and max(ys) < board[3] + 20, "o rótulo não está logo abaixo"
    assert max(xs) - min(xs) > 2 * (max(ys) - min(ys)), "o rótulo está deitado"
    assert (min(xs) + max(xs)) / 2 == pytest.approx(180.0, abs=4.0), "não está centralizado"
