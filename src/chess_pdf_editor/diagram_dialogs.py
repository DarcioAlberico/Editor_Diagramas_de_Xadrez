"""O que a galeria, o navegador e o estilo em lote têm em comum.

As três janelas renderizam num `GalleryWorker`, e duas delas editam os mesmos quatro
campos de um diagrama. As cópias divergiram onde mais doía: na espera pela thread e no
que cada campo grava (§61).
"""
from __future__ import annotations

from typing import Callable, Optional, Sequence

from PySide6 import QtCore, QtWidgets

from .logging_config import get_logger
from .types import MAX_BORDER_WIDTH_PT, MAX_FULLMOVE_NUMBER, OverlayOperation

logger = get_logger("gallery")

KIND_OPERATION = "operation"
KIND_CANDIDATE = "candidate"


def disable_auto_default(dialog: QtWidgets.QDialog) -> None:
    """Nenhum botão responde ao Enter.

    Num `QDialog` todo `QPushButton` nasce `autoDefault`, e Enter num campo aciona o
    primeiro da janela: `Anterior` no navegador, `Mostrar tudo` na galeria — que
    apagava o filtro que se acabou de digitar. Aqui Enter não tem o que acionar: os
    campos já aplicam o valor enquanto se digita.
    """
    for button in dialog.findChildren(QtWidgets.QPushButton):
        button.setAutoDefault(False)
        button.setDefault(False)


class _RenderRelay(QtCore.QObject):
    """Entrega à janela os sinais de **um** render, enquanto ele for o atual.

    É filho do worker e morre com ele, levando o que ainda estiver na fila.
    """

    def __init__(self, dialog: RenderWorkerMixin, worker: QtCore.QThread) -> None:
        super().__init__(worker)
        self._dialog = dialog
        self._worker = worker

    def _is_current(self) -> bool:
        return self._dialog._worker is self._worker

    @QtCore.Slot(object, bytes, bytes)
    def thumbnail(self, key: object, before_png: bytes, after_png: bytes) -> None:
        if self._is_current():
            self._dialog._on_thumbnail_ready(key, before_png, after_png)

    @QtCore.Slot(int, int)
    def progress(self, done: int, total: int) -> None:
        if self._is_current():
            self._dialog._on_progress(done, total)

    @QtCore.Slot(object, str)
    def failure(self, key: object, message: str) -> None:
        if self._is_current():
            self._dialog._on_item_failed(key, message)

    @QtCore.Slot(bool)
    def completed(self, _canceled: bool) -> None:
        if self._is_current():
            self._dialog._worker = None
            self._dialog._on_completed()


class RenderWorkerMixin:
    """Um render por vez, e só o render **atual** tem voz.

    `wait()` espera a thread, não os sinais: o que ela já emitiu continua na fila e
    chega depois de o render seguinte começar. Sem distinguir os dois, o `completed`
    do cancelado soltava a referência do novo — que ninguém mais esperava ao fechar, e
    uma `QThread` destruída rodando derruba o processo — e a miniatura dele caía na
    célula de outro diagrama.
    """

    _worker: Optional[QtCore.QThread] = None

    def _launch_worker(self, worker: QtCore.QThread) -> None:
        relay = _RenderRelay(self, worker)
        worker.thumbnail_ready.connect(relay.thumbnail)
        worker.progress.connect(relay.progress)
        worker.item_failed.connect(relay.failure)
        worker.completed.connect(relay.completed)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def stop_worker(self) -> None:
        """Para o render e espera a thread sair — a lição do Sprint 5.1."""
        worker, self._worker = self._worker, None
        if worker is None:
            return
        worker.cancel()
        if not worker.wait(5000):  # pragma: no cover - só num render patológico
            logger.warning("Render não terminou em 5s; encerrando à força")
            worker.terminate()
            worker.wait(1000)

    def _on_progress(self, done: int, total: int) -> None:
        """A janela de um diagrama só não tem barra para mover."""


class DiagramFieldsMixin:
    """Os quatro campos por diagrama que cabem numa linha, e o que cada um grava."""

    #: Guarda contra o preenchimento gravar de volta no objeto que acabou de ser lido —
    #: e marcar o projeto como alterado só por navegar.
    _loading_fields = False

    _operations: Sequence[OverlayOperation]
    _candidates: Sequence[OverlayOperation]

    def _entry_at(self, key: Optional[tuple[str, int]]) -> Optional[OverlayOperation]:
        """A operação por trás de uma chave, ou `None` se ela não existe mais."""
        if not key:
            return None
        kind, index = str(key[0]), int(key[1])
        source = self._operations if kind == KIND_OPERATION else self._candidates
        return source[index] if 0 <= index < len(source) else None

    def _build_diagram_fields(self, on_edited: Callable[[str], None]) -> None:
        """Cria os campos. `on_edited` recebe o nome do atributo que mudou."""
        self.side_combo = QtWidgets.QComboBox()
        self.side_combo.addItem("Brancas", "w")
        self.side_combo.addItem("Pretas", "b")

        self.move_spin = QtWidgets.QSpinBox()
        self.move_spin.setRange(1, MAX_FULLMOVE_NUMBER)

        # Três estados, como o campo do modelo: `Padrão` deixa a opção global valer, e
        # é diferente de um `Não` escolhido para este diagrama (§52.1).
        self.lichess_combo = QtWidgets.QComboBox()
        self.lichess_combo.addItem("Padrão", None)
        self.lichess_combo.addItem("Com link", True)
        self.lichess_combo.addItem("Sem link", False)

        self.border_spin = QtWidgets.QDoubleSpinBox()
        self.border_spin.setRange(0.0, MAX_BORDER_WIDTH_PT)
        self.border_spin.setSingleStep(0.25)
        self.border_spin.setSuffix(" pt")

        def notify(name: str) -> None:
            if not self._loading_fields:
                on_edited(name)

        self.side_combo.currentIndexChanged.connect(lambda _i: notify("side_to_move"))
        self.move_spin.valueChanged.connect(lambda _v: notify("fullmove_number"))
        self.lichess_combo.currentIndexChanged.connect(lambda _i: notify("include_lichess_link"))
        self.border_spin.valueChanged.connect(lambda _v: notify("border_width_pt"))

    def _load_diagram_fields(self, entry: OverlayOperation) -> None:
        self._loading_fields = True
        try:
            self.side_combo.setCurrentIndex(1 if entry.side_to_move == "b" else 0)
            self.move_spin.setValue(entry.fullmove_number)
            self.lichess_combo.setCurrentIndex(
                self.lichess_combo.findData(entry.include_lichess_link)
            )
            self.border_spin.setValue(entry.border_width_pt)
        finally:
            self._loading_fields = False

    def _store_diagram_field(self, entry: OverlayOperation, name: str) -> None:
        """Grava **um** campo.

        Gravar os quatro a cada mexida devolvia ao diagrama os outros três como
        estavam quando a janela os leu, desfazendo o que a principal mudou depois.
        """
        widget = {
            "side_to_move": self.side_combo,
            "fullmove_number": self.move_spin,
            "include_lichess_link": self.lichess_combo,
            "border_width_pt": self.border_spin,
        }[name]
        is_combo = isinstance(widget, QtWidgets.QComboBox)
        setattr(entry, name, widget.currentData() if is_combo else widget.value())
