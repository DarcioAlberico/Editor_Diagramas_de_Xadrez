import chess

from chess_pdf_editor.study import StudyGame


def test_study_push_undo_redo():
    game = StudyGame()
    san = game.push_move(chess.Move.from_uci("e2e4"))
    assert san == "e4"
    assert game.board.fen().startswith("rnbqkbnr/pppppppp/8/8/4P3")

    assert game.undo() is True
    assert game.board.fen().split()[0] == chess.STARTING_BOARD_FEN

    assert game.redo() is True
    assert game.board.fen().startswith("rnbqkbnr/pppppppp/8/8/4P3")


def test_study_illegal_move():
    game = StudyGame()
    try:
        game.push_move(chess.Move.from_uci("e2e5"))
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_study_truncate_redo_after_new_move():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    assert game.undo() is True
    game.push_move(chess.Move.from_uci("c7c5"))
    assert game.redo() is False
    assert game.board.fen().startswith("rnbqkbnr/pp1ppppp/8/2p5/4P3")


def test_study_alternate_move_creates_variation():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    assert game.undo() is True

    game.push_move(chess.Move.from_uci("c7c5"))
    pgn = game.to_pgn(include_all=True)

    assert "1. e4 e5" in pgn
    assert "( 1... c5 )" in pgn
    assert game.current_variation_info() == (2, 2)
    assert game.select_sibling_variation(1) is True
    assert game.san_line() == ["e4", "e5"]


def test_study_imports_variations_and_subvariations():
    game = StudyGame()
    game.load_pgn("1. e4 ( 1. d4 d5 ) e5 ( 1... c5 ( 1... e6 ) ) 2. Nf3 *")

    assert game.san_line() == ["e4", "e5", "Nf3"]
    assert game.goto_path("e2e4|e7e5") is True
    assert game.select_sibling_variation(1) is True
    assert game.san_line() == ["e4", "c5"]


def test_study_move_tree_lists_variations_together():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    assert game.undo() is True
    game.push_move(chess.Move.from_uci("c7c5"))

    tree = game.move_tree()

    assert tree[0]["san"] == "e4"
    assert tree[1]["san"] == "e5"
    assert [child["san"] for child in tree[0]["children"]] == ["c5"]
    assert [child["path"] for child in tree[0]["children"]] == ["e2e4|c7c5"]


def test_study_move_entries_keep_variation_continuations_nested():
    game = StudyGame()
    game.load_pgn("1. e4 e5 ( 1... c5 2. Nf3 ) 2. Bc4 *")

    entries = game.move_entries()

    assert [entry.san for entry in entries] == ["e4", "e5", "Bc4"]
    assert [child.san for child in entries[0].children] == ["c5"]
    assert [child.san for child in entries[0].children[0].children] == ["Nf3"]


def test_study_move_tree_keeps_alternate_first_move_continuation_nested():
    game = StudyGame()
    game.load_pgn("1. e4 ( 1. d4 d5 ) e5 *")

    tree = game.move_tree()

    assert [entry["san"] for entry in tree] == ["e4", "e5", "d4"]
    assert [child["san"] for child in tree[2]["children"]] == ["d5"]


def test_study_pgn_comments_can_target_variation_paths():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    assert game.undo() is True
    game.push_move(chess.Move.from_uci("c7c5"))

    pgn = game.to_pgn(
        move_comments={
            "e2e4|e7e5": {"before": "", "after": "Variante aberta"},
            "e2e4|c7c5": {"before": "", "after": "Siciliana"},
        },
        include_all=True,
    )

    assert "c5 { Siciliana }" in pgn
    assert "e5 { Variante aberta }" in pgn


def test_study_pgn_before_comment_stays_inside_variation_path():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    assert game.undo() is True
    game.push_move(chess.Move.from_uci("c7c5"))

    pgn = game.to_pgn(
        move_comments={
            "e2e4|c7c5": {"before": "Antes da variante", "after": ""},
        },
        include_all=True,
    )

    assert "( { Antes da variante } 1... c5 )" in pgn
    assert "e4 { Antes da variante } 1... e5" not in pgn


def test_study_custom_start_fen_has_setup_tags():
    game = StudyGame("8/8/8/3k4/8/8/4K3/8 w - - 0 1")
    pgn = game.to_pgn()
    assert '[SetUp "1"]' in pgn
    assert '[FEN "8/8/8/3k4/8/8/4K3/8 w - - 0 1"]' in pgn


def test_study_custom_start_fen_black_to_move_accepts_black_first_move():
    game = StudyGame("4k3/8/8/8/8/8/8/4K3 b - - 0 1")
    san = game.push_move(chess.Move.from_uci("e8d8"))

    assert san == "Kd8"
    assert game.board.turn == chess.WHITE


def test_study_san_and_goto_path():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("c7c5"))
    game.push_move(chess.Move.from_uci("g1f3"))

    assert game.san_line() == ["e4", "c5", "Nf3"]
    assert game.cursor == 3
    assert game.goto_path("e2e4") is True
    assert game.cursor == 1
    assert game.last_move() == chess.Move.from_uci("e2e4")
    assert game.goto_path("e2e4|c7c5|g1f3") is True
    assert game.cursor == 3
    assert game.goto_path("e2e4|h7h5") is False
    assert game.cursor == 3


def test_study_load_pgn():
    game = StudyGame()
    pgn_text = """[Event "Test"]
[Site "Local"]
[Date "2026.02.23"]
[Round "-"]
[White "W"]
[Black "B"]
[Result "*"]

1. e4 c5 2. Nf3 d6 *
"""
    game.load_pgn(pgn_text)
    assert game.san_line() == ["e4", "c5", "Nf3", "d6"]
    assert game.cursor == 4
    assert game.board.fen().startswith("rnbqkbnr/pp2pppp/3p4/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R")


def test_study_load_pgn_returns_mainline_comments():
    game = StudyGame()
    pgn_text = """[Event "Test"]
[Site "Local"]
[Date "2026.05.17"]
[Round "-"]
[White "W"]
[Black "B"]
[Result "*"]

{ Plano inicial } 1. e4 { Centro ocupado } e5 2. Nf3 { Desenvolve } *
"""

    comments = game.load_pgn(pgn_text)

    assert game.san_line() == ["e4", "e5", "Nf3"]
    assert comments == {
        "0": {"before": "Plano inicial", "after": ""},
        "e2e4": {"before": "", "after": "Centro ocupado"},
        "e2e4|e7e5|g1f3": {"before": "", "after": "Desenvolve"},
    }


def test_study_pgn_comments_before_and_after():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    pgn = game.to_pgn(comment_before="Plano inicial", comment_after="Depois de e4")

    assert "{ Plano inicial }" in pgn
    assert "e4 { Depois de e4 }" in pgn


def test_study_pgn_comments_can_target_current_ply():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    pgn = game.to_pgn(
        comment_before="Antes de e5",
        comment_after="Depois de e5",
        comment_ply=2,
    )

    assert "e4 { Antes de e5 }" in pgn
    assert "e5 { Depois de e5 }" in pgn


def test_study_pgn_keeps_comments_for_multiple_moves():
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    game.push_move(chess.Move.from_uci("g1f3"))
    game.goto_path("e2e4")

    pgn = game.to_pgn(
        move_comments={
            1: {"before": "Antes de e4", "after": "Depois de e4"},
            3: {"before": "Antes de Nf3", "after": "Depois de Nf3"},
        },
        include_all=True,
    )

    assert "{ Antes de e4 }" in pgn
    assert "e4 { Depois de e4 }" in pgn
    assert "{ Antes de Nf3 }" in pgn
    assert "Nf3 { Depois de Nf3 }" in pgn


def _with_two_replies() -> StudyGame:
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    game.goto_path("e2e4")
    game.push_move(chess.Move.from_uci("c7c5"))
    return game


def test_the_variation_counter_says_which_of_how_many() -> None:
    game = _with_two_replies()
    assert game.current_variation_info() == (2, 2)
    assert game.select_sibling_variation(1) is True
    assert game.current_variation_info() == (1, 2)
    assert game.san_line() == ["e4", "e5"]
    game.goto_path("e2e4")
    assert game.select_sibling_variation(1) is False
    assert game.undo() is True
    assert game.current_variation_info() == (0, 0)
    assert game.select_sibling_variation(1) is False
    assert game.undo() is False


def test_the_move_list_numbers_both_sides() -> None:
    line = _with_two_replies()
    line.goto_path("e2e4|e7e5")
    labels = {}

    def _walk(entries):
        for entry in entries:
            labels[entry.san] = entry.label
            _walk(entry.children)

    _walk(line.move_entries())
    assert labels["e4"] == "1."
    assert labels["c5"] == "1..."


def test_a_comment_only_after_the_move_reaches_the_pgn() -> None:
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    assert "{ Boa }" in game.to_pgn(comment_after="Boa", comment_ply=1)


def test_an_old_project_comment_on_the_last_move_is_kept() -> None:
    game = StudyGame()
    game.push_move(chess.Move.from_uci("e2e4"))
    game.push_move(chess.Move.from_uci("e7e5"))
    comments = {"2": {"after": "fim"}, "3": {"after": "não existe"}}
    assert game.comments_by_path(comments) == {"e2e4|e7e5": {"after": "fim"}}


def test_comments_do_not_duplicate_the_line_they_annotate() -> None:
    game = _with_two_replies()
    pgn = game.to_pgn(comment_after="Siciliana")
    assert pgn.count("e4") == 1
    assert pgn.count("c5") == 1
    assert "c5 { Siciliana }" in pgn
