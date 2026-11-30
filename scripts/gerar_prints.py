"""Gera os prints do README em assets/prints/ a partir da janela de verdade,
com um pendrive simulado (nada é lido nem gravado em disco real).

    python3 scripts/gerar_prints.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PyQt6.QtWidgets import QApplication, QStyleFactory  # noqa: E402

from simple_format.app import Janela  # noqa: E402
from tests.falso_udisks import BarramentoFalso, GiB, estado_inicial  # noqa: E402

DESTINO = RAIZ / "assets" / "prints"


def main():
    app = QApplication([])
    if "Breeze" in QStyleFactory.keys():  # noqa: SIM118 — função do Qt, não dict
        app.setStyle("Breeze")
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nome, tamanho in (("janela.png", int(14.5 * GiB)), ("janela-64gb.png", int(59.5 * GiB))):
        j = Janela(fabrica=lambda t=tamanho: BarramentoFalso(estado_inicial(tamanho=t)))
        j.timer_lista.stop()
        j.show()
        app.processEvents()
        j.grab().save(str(DESTINO / nome))
        print(DESTINO / nome)
        j.close()


if __name__ == "__main__":
    main()
