from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

Rect = tuple[float, float, float, float]

# Limites dos campos de um diagrama. Quatro janelas editam estes valores, e uma
# delas com um teto menor regrava **cortado** o que outra aceitou: a janela principal
# parava em 500 lances e 30 pt, a galeria e o navegador em 10 pt de borda (§61).
MAX_FULLMOVE_NUMBER = 9999
MAX_PADDING_PT = 40.0
MAX_BORDER_WIDTH_PT = 12.0


@dataclass
class OcrBoardResult:
    fen: str
    xc: float
    yc: float
    width: float
    height: float
    confidence: Optional[float] = None

    def rect_in(self, area: Rect) -> Rect:
        """Onde o tabuleiro está dentro de `area` (o motor responde em frações dela)."""
        x0, y0, x1, y1 = area
        w, h = max(1.0, x1 - x0), max(1.0, y1 - y0)
        return (
            x0 + (self.xc - self.width / 2.0) * w,
            y0 + (self.yc - self.height / 2.0) * h,
            x0 + (self.xc + self.width / 2.0) * w,
            y0 + (self.yc + self.height / 2.0) * h,
        )


@dataclass
class OcrPrediction:
    request_id: str
    status: int
    message: Optional[str]
    results: list[OcrBoardResult]


@dataclass
class OverlayOperation:
    page_num: int
    rect_pdf: Rect
    fen: str
    side_to_move: str = "w"
    fullmove_number: int = 1
    source: str = "manual"
    confidence: Optional[float] = None
    whiteout_padding_pt: float = 0.5
    whiteout_padding_left_pt: float = 0.5
    whiteout_padding_top_pt: float = 0.5
    whiteout_padding_right_pt: float = 0.5
    whiteout_padding_bottom_pt: float = 0.5
    border_width_pt: float = 0.0
    #: Link Lichess **deste** diagrama. `None` segue a opção global; `True`/`False`
    #: mandam nela. Três estados e não dois: com dois, todo projeto antigo teria de
    #: nascer com um valor escolhido por nós em cada diagrama, e mudar a global
    #: depois deixaria de surtir efeito em qualquer um deles.
    include_lichess_link: Optional[bool] = None


@dataclass
class EraseOperation:
    page_num: int
    rect_pdf: Rect


@dataclass
class StudyPosition:
    page_num: int
    rect_pdf: Rect
    fen: str
    side_to_move: str = "w"
    fullmove_number: int = 1
    pgn: str = ""
    comment_before: str = ""
    comment_after: str = ""
    move_comments: dict[str, dict[str, str]] = field(default_factory=dict)
    note: str = ""
