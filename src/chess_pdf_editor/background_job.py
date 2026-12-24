"""O par "thread + janela de progresso" das três tarefas longas.

Reconhecer o livro, exportar o PDF e exportar os diagramas repetiam o mesmo ciclo. A
regra que importa: a janela de progresso só fecha quando a thread confirma que
terminou — fechá-la ao clicar em `Cancelar` deixaria a thread órfã.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6 import QtCore, QtWidgets


def open_progress(
    parent: QtWidgets.QWidget,
    title: str,
    label: str,
    maximum: int,
    on_cancel: Callable[[], None],
) -> QtWidgets.QProgressDialog:
    progress = QtWidgets.QProgressDialog(label, "Cancelar", 0, maximum, parent)
    progress.setWindowTitle(title)
    progress.setWindowModality(QtCore.Qt.WindowModal)
    progress.setMinimumDuration(0)
    progress.setAutoClose(False)
    progress.setAutoReset(False)
    progress.setValue(0)
    progress.canceled.connect(on_cancel)
    return progress


def show_progress(
    progress: Optional[QtWidgets.QProgressDialog], done: int, total: int, label: str
) -> None:
    if progress is None:
        return
    progress.setMaximum(max(1, total))
    progress.setValue(done)
    progress.setLabelText(label)


def request_stop(
    worker: Optional[QtCore.QThread], progress: Optional[QtWidgets.QProgressDialog], label: str
) -> None:
    """Pede parada e diz isso na tela; quem fecha a janela é o fim da thread."""
    if worker is not None:
        worker.cancel()
    if progress is not None:
        progress.setLabelText(label)


def release_job(
    worker: Optional[QtCore.QThread], progress: Optional[QtWidgets.QProgressDialog]
) -> None:
    if progress is not None:
        progress.close()
    if worker is not None:
        worker.wait()
        worker.deleteLater()
