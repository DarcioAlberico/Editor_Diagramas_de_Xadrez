from chess_pdf_editor.renderer import _merida_rows


def test_merida_rows_start_position():
    rows = _merida_rows("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR")
    assert rows == [
        "tMvWlVmT",
        "OoOoOoOo",
        " + + + +",
        "+ + + + ",
        " + + + +",
        "+ + + + ",
        "pPpPpPpP",
        "RnBqKbNr",
    ]


def test_merida_rows_empty_board():
    rows = _merida_rows("8/8/8/8/8/8/8/8")
    assert rows == [
        " + + + +",
        "+ + + + ",
        " + + + +",
        "+ + + + ",
        " + + + +",
        "+ + + + ",
        " + + + +",
        "+ + + + ",
    ]


def test_a_broken_font_falls_back_to_another_renderer(tmp_path, monkeypatch):
    """O caminho vetorial já se defendia; o PNG levava a exportação junto (§61)."""
    from chess_pdf_editor import renderer

    ruim = tmp_path / "Merida.ttf"
    ruim.write_bytes(b"isto nao e uma fonte")
    monkeypatch.setenv("CHESS_MERIDA_FONT", str(ruim))
    assert renderer.render_board_png("8/8/8/4k3/8/8/4K3/8", 128).startswith(b"\x89PNG")
