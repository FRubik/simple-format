"""Janela no estilo do "Formatar" do Windows."""

import argparse
import sys

from PyQt6.QtCore import QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import padroes, udisks


class Trabalho(QThread):
    concluido = pyqtSignal(object)  # ponto de montagem ou None
    falhou = pyqtSignal(str)

    def __init__(self, fabrica, unidade, fs, rotulo, cluster, rapida):
        super().__init__()
        self.fabrica = fabrica
        self.args = (unidade, fs, rotulo, cluster, rapida)

    def run(self):
        try:
            bus = self.fabrica()  # conexão própria desta thread
            try:
                self.concluido.emit(udisks.formatar(bus, *self.args))
            finally:
                bus.fechar()
        except udisks.ErroFormatacao as e:
            self.falhou.emit(str(e))
        except Exception as e:  # noqa: BLE001 — mostrar qualquer falha ao usuário
            self.falhou.emit(f"Erro inesperado: {e}")


class Janela(QWidget):
    def __init__(self, inicial: str | None = None, incluir_loop: bool = False, fabrica=udisks.Barramento):
        super().__init__()
        self.fabrica = fabrica  # cria conexões D-Bus (trocada nos testes)
        self.bus = fabrica()
        self.incluir_loop = incluir_loop
        self.unidades: list[udisks.Unidade] = []
        self._assinatura = None  # None = lista nunca preenchida
        self.trabalho: Trabalho | None = None

        self.setWindowIcon(QIcon.fromTheme("drive-removable-media"))
        self.setFixedWidth(320)

        self.cb_unidade = QComboBox()
        self.cb_capacidade = QComboBox()
        self.cb_fs = QComboBox()
        self.cb_cluster = QComboBox()
        self.bt_restaurar = QPushButton("Restaurar padrões do dispositivo")
        self.ed_rotulo = QLineEdit()
        self.ck_rapida = QCheckBox("Formatação Rápida")
        self.ck_rapida.setChecked(True)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(14)
        self.bt_iniciar = QPushButton("Iniciar")
        self.bt_fechar = QPushButton("Fechar")
        self.bt_iniciar.setDefault(True)

        lay = QVBoxLayout(self)
        for rotulo, w in (
            ("Unidade:", self.cb_unidade),
            ("Capacidade:", self.cb_capacidade),
            ("Sistema de arquivos:", self.cb_fs),
            ("Tamanho da unidade de alocação:", self.cb_cluster),
        ):
            lay.addWidget(QLabel(rotulo))
            lay.addWidget(w)
            lay.addSpacing(4)
        lay.addSpacing(6)
        lay.addWidget(self.bt_restaurar)
        lay.addSpacing(10)
        lay.addWidget(QLabel("Rótulo do volume"))
        lay.addWidget(self.ed_rotulo)
        grupo = QGroupBox("Opções de formatação")
        gl = QVBoxLayout(grupo)
        gl.addWidget(self.ck_rapida)
        lay.addSpacing(6)
        lay.addWidget(grupo)
        lay.addSpacing(10)
        lay.addWidget(self.barra)
        lay.addSpacing(16)
        botoes = QHBoxLayout()
        botoes.addStretch()
        botoes.addWidget(self.bt_iniciar)
        botoes.addWidget(self.bt_fechar)
        lay.addLayout(botoes)

        self.cb_unidade.currentIndexChanged.connect(self._unidade_mudou)
        self.cb_fs.currentIndexChanged.connect(self._fs_mudou)
        self.ed_rotulo.textEdited.connect(self._rotulo_editado)
        self.bt_restaurar.clicked.connect(self._restaurar)
        self.bt_iniciar.clicked.connect(self._iniciar)
        self.bt_fechar.clicked.connect(self.close)

        self._atualizar_lista(preferir=inicial)
        # Pendrive conectado/removido com a janela aberta
        self.timer_lista = QTimer(self, interval=2000, timeout=self._atualizar_lista)
        self.timer_lista.start()
        self.timer_prog = QTimer(self, interval=500, timeout=self._mostrar_progresso)

    # ---------- lista de unidades ----------
    def _atualizar_lista(self, preferir: str | None = None):
        if self.trabalho is not None:
            return
        try:
            novas = udisks.listar(self.bus.objetos(), self.incluir_loop)
        except Exception:  # noqa: BLE001 — UDisks reiniciando etc.
            return
        assinatura = [(u.dispositivo, u.tamanho, u.rotulo, u.sistema) for u in novas]
        if assinatura == self._assinatura:
            return
        self._assinatura = assinatura
        atual = preferir or (self.unidade.dispositivo if self.unidade else None)
        self.unidades = novas
        self.cb_unidade.blockSignals(True)
        self.cb_unidade.clear()
        for u in novas:
            self.cb_unidade.addItem(u.descricao())
        if not novas:
            self.cb_unidade.addItem("Nenhuma unidade removível encontrada")
        idx = next((i for i, u in enumerate(novas) if u.dispositivo == atual), 0)
        self.cb_unidade.setCurrentIndex(idx)
        self.cb_unidade.blockSignals(False)
        self._unidade_mudou()

    @property
    def unidade(self) -> udisks.Unidade | None:
        i = self.cb_unidade.currentIndex()
        return self.unidades[i] if 0 <= i < len(self.unidades) else None

    def _unidade_mudou(self):
        u = self.unidade
        tem = u is not None
        for w in (
            self.cb_capacidade,
            self.cb_fs,
            self.cb_cluster,
            self.bt_restaurar,
            self.ed_rotulo,
            self.ck_rapida,
            self.bt_iniciar,
        ):
            w.setEnabled(tem)
        self.cb_capacidade.clear()
        if not tem:
            self.setWindowTitle("Formatar")
            self.cb_fs.clear()
            self.cb_cluster.clear()
            self.ed_rotulo.clear()
            return
        self.setWindowTitle(f"Formatar {u.rotulo or 'Unidade'} ({u.nome})")
        self.cb_capacidade.addItem(padroes.texto_tamanho(u.tamanho))
        self.ed_rotulo.setText(u.rotulo)
        self._restaurar()

    # ---------- sistema de arquivos / cluster / rótulo ----------
    def _restaurar(self):
        u = self.unidade
        if u is None:
            return
        disponiveis = padroes.sistemas_disponiveis(u.tamanho)
        padrao = padroes.fs_padrao(u.tamanho)
        if padrao not in disponiveis:
            padrao = disponiveis[0]
        self.cb_fs.blockSignals(True)
        self.cb_fs.clear()
        for fs in disponiveis:
            nome = padroes.SISTEMAS[fs]["nome"]
            self.cb_fs.addItem(f"{nome} (Padrão)" if fs == padrao else nome, fs)
        self.cb_fs.setCurrentIndex(disponiveis.index(padrao))
        self.cb_fs.blockSignals(False)
        self._fs_mudou()

    def _fs_mudou(self):
        u, fs = self.unidade, self.cb_fs.currentData()
        if u is None or fs is None:
            return
        self.cb_cluster.clear()
        padrao = padroes.cluster_padrao(fs, u.tamanho)
        for c in padroes.clusters_validos(fs, u.tamanho):
            self.cb_cluster.addItem(padroes.texto_cluster(c), c)
        self.cb_cluster.setCurrentIndex(max(0, self.cb_cluster.findData(padrao)))
        self.ed_rotulo.setMaxLength(padroes.SISTEMAS[fs]["max_rotulo"])
        self._rotulo_editado()

    def _rotulo_editado(self):
        fs = self.cb_fs.currentData()
        if fs is None:
            return
        texto = self.ed_rotulo.text()
        limpo = padroes.limpar_rotulo(fs, texto)
        if limpo != texto.strip():
            pos = self.ed_rotulo.cursorPosition()
            self.ed_rotulo.setText(limpo)
            self.ed_rotulo.setCursorPosition(min(pos, len(limpo)))

    # ---------- formatação ----------
    def _iniciar(self):
        u = self.unidade
        if u is None:
            return
        resp = QMessageBox.warning(
            self,
            self.windowTitle(),
            "AVISO: a formatação apagará TODOS os dados desta unidade:\n\n"
            f"{u.descricao()}\n\n"
            "Para formatar a unidade, clique em OK. Para sair, clique em Cancelar.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if resp != QMessageBox.StandardButton.Ok:
            return
        fs = self.cb_fs.currentData()
        rotulo = padroes.limpar_rotulo(fs, self.ed_rotulo.text())
        self._ocupado(True)
        self.trabalho = Trabalho(
            self.fabrica, u, fs, rotulo, self.cb_cluster.currentData(), self.ck_rapida.isChecked()
        )
        self.trabalho.concluido.connect(self._terminou)
        self.trabalho.falhou.connect(self._falhou)
        self.trabalho.start()

    def _ocupado(self, sim: bool):
        for w in (
            self.cb_unidade,
            self.cb_capacidade,
            self.cb_fs,
            self.cb_cluster,
            self.bt_restaurar,
            self.ed_rotulo,
            self.ck_rapida,
            self.bt_iniciar,
            self.bt_fechar,
        ):
            w.setEnabled(not sim)
        if sim:
            self.barra.setRange(0, 0)  # animação de "ocupado" até haver porcentagem
            self.timer_prog.start()
        else:
            self.timer_prog.stop()

    def _mostrar_progresso(self):
        u = self.unidade
        try:
            frac = udisks.progresso(self.bus.objetos(), u) if u else None
        except Exception:  # noqa: BLE001 — sem medida neste instante
            frac = None
        if frac is None:
            self.barra.setRange(0, 0)
        else:
            self.barra.setRange(0, 1000)
            self.barra.setValue(int(frac * 1000))

    def _fim_trabalho(self):
        self.trabalho.wait()
        self.trabalho = None
        self._ocupado(False)

    def _terminou(self, montagem):
        self._fim_trabalho()
        self.barra.setRange(0, 1000)
        self.barra.setValue(1000)
        extra = f"\n\nMontada em {montagem}" if montagem else ""
        QMessageBox.information(self, self.windowTitle(), "Formatação concluída." + extra)
        self.barra.setValue(0)
        self._assinatura = None  # força recarregar (rótulo/sistema novos)
        self._atualizar_lista()

    def _falhou(self, msg):
        self._fim_trabalho()
        self.barra.setRange(0, 1000)
        self.barra.setValue(0)
        QMessageBox.critical(self, self.windowTitle(), "Não foi possível concluir a formatação.\n\n" + msg)
        self._assinatura = None
        self._atualizar_lista()

    def closeEvent(self, ev):
        if self.trabalho is not None:
            QMessageBox.information(self, self.windowTitle(), "Aguarde o fim da formatação para fechar.")
            ev.ignore()
        else:
            ev.accept()


def main():
    ap = argparse.ArgumentParser(description="Formatador simples de pendrives e cartões")
    ap.add_argument("dispositivo", nargs="?", help="ex.: /dev/sdb (já vem selecionado)")
    ap.add_argument("--loop", action="store_true", help="lista também imagens de disco (loop), para testes")
    args, resto = ap.parse_known_args()
    app = QApplication([sys.argv[0], *resto])
    app.setApplicationName("Simple Format")
    app.setDesktopFileName("simple-format")
    j = Janela(args.dispositivo, args.loop)
    j.show()
    sys.exit(app.exec())
