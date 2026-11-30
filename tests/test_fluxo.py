"""Ponta a ponta contra o UDisks falso: a formatação inteira e a janela."""

import time
import unittest
from unittest import mock

from PyQt6.QtWidgets import QApplication, QMessageBox

from simple_format import udisks as u
from simple_format.app import Janela
from tests.falso_udisks import BASE, BarramentoFalso, GiB, estado_inicial

APP = QApplication.instance() or QApplication([])  # referência global: sem ela o Qt aborta


@mock.patch.object(u, "setor_logico", return_value=512)
class TestFormatar(unittest.TestCase):
    def test_rapida_fat32(self, _):
        bus = BarramentoFalso()
        (un,) = u.listar(bus.objetos())
        ponto = u.formatar(bus, un, "vfat", "CAMERA", 16384, rapida=True)

        self.assertEqual(bus.metodos(), ["Unmount", "Format", "CreatePartitionAndFormat", "Mount"])
        _, _, (tabela, opcoes) = bus.chamadas[1]
        self.assertEqual((tabela, opcoes), ("dos", {}))  # rápida: sem zerar o disco
        _, _, corpo = bus.chamadas[2]
        self.assertEqual(corpo[:3], (0, 0, "0x0c"))  # tamanho 0 = ocupa tudo; tipo FAT32 LBA
        self.assertEqual(corpo[5], "vfat")
        self.assertEqual(corpo[6]["label"], ("s", "CAMERA"))
        self.assertEqual(corpo[6]["mkfs-args"], ("as", ["-F", "32", "-s", "32"]))
        self.assertEqual(ponto, "/run/media/felipe/CAMERA")

        (depois,) = u.listar(bus.objetos())  # o que o usuário vê na lista
        self.assertEqual((depois.rotulo, depois.sistema), ("CAMERA", "vfat"))
        self.assertEqual(len(depois.blocos), 2)

    def test_completa_zera_o_disco(self, _):
        bus = BarramentoFalso()
        (un,) = u.listar(bus.objetos())
        u.formatar(bus, un, "exfat", "Dados", 131072, rapida=False)
        _, _, (_, opcoes) = bus.chamadas[1]
        self.assertEqual(opcoes, {"erase": ("s", "zero")})

    def test_ext4_fica_com_o_usuario(self, _):
        bus = BarramentoFalso()
        (un,) = u.listar(bus.objetos())
        u.formatar(bus, un, "ext4", "linux", 4096, rapida=True)
        corpo = bus.chamadas[2][2]
        self.assertEqual(corpo[2], "0x83")
        self.assertEqual(corpo[6]["take-ownership"], ("b", True))

    def test_unidade_em_uso(self, _):
        bus = BarramentoFalso(ocupado=True)
        (un,) = u.listar(bus.objetos())
        with self.assertRaisesRegex(u.ErroFormatacao, "em uso"):
            u.formatar(bus, un, "vfat", "X", 8192, rapida=True)
        self.assertEqual(bus.metodos(), ["Unmount"])  # nada foi apagado


@mock.patch.object(u, "setor_logico", return_value=512)
class TestJanela(unittest.TestCase):
    def abrir(self, bus):
        j = Janela(fabrica=lambda: bus)
        j.timer_lista.stop()
        return j

    def esperar(self, j):
        fim = time.monotonic() + 10
        while j.trabalho is not None and time.monotonic() < fim:
            APP.processEvents()
            time.sleep(0.01)
        self.assertIsNone(j.trabalho, "a formatação não terminou")

    def test_campos_como_windows(self, _):
        j = self.abrir(BarramentoFalso())
        self.assertEqual(j.windowTitle(), "Formatar PENDRIVE (sdb)")
        self.assertEqual(j.cb_capacidade.currentText(), "14,5 GB")
        self.assertEqual(j.cb_fs.currentText(), "FAT32 (Padrão)")
        self.assertEqual(j.cb_cluster.currentText(), "8192 bytes")
        self.assertEqual(j.ed_rotulo.text(), "PENDRIVE")
        self.assertTrue(j.ck_rapida.isChecked())

    def test_disco_grande_vem_em_exfat(self, _):
        j = self.abrir(BarramentoFalso(estado_inicial(tamanho=int(59.5 * GiB))))
        self.assertEqual(j.cb_fs.currentText(), "exFAT (Padrão)")
        self.assertEqual(j.cb_cluster.currentText(), "128 kilobytes")

    def test_restaurar_padroes(self, _):
        j = self.abrir(BarramentoFalso())
        j.cb_fs.setCurrentIndex(j.cb_fs.findData("ntfs"))
        j.cb_cluster.setCurrentIndex(0)
        j.bt_restaurar.click()
        self.assertEqual((j.cb_fs.currentData(), j.cb_cluster.currentText()), ("vfat", "8192 bytes"))

    def test_rotulo_segue_o_sistema(self, _):
        j = self.abrir(BarramentoFalso())
        j.ed_rotulo.setText("minha camera")
        j.ed_rotulo.textEdited.emit("minha camera")
        self.assertEqual(j.ed_rotulo.text(), "MINHA CAMER")

    def test_sem_unidade(self, _):
        objs = estado_inicial()
        del objs[BASE + "sdb"], objs[BASE + "sdb1"]
        j = self.abrir(BarramentoFalso(objs))
        self.assertEqual(j.cb_unidade.currentText(), "Nenhuma unidade removível encontrada")
        self.assertFalse(j.bt_iniciar.isEnabled())

    def test_cancelar_no_aviso_nao_mexe_em_nada(self, _):
        bus = BarramentoFalso()
        j = self.abrir(bus)
        with mock.patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Cancel):
            j.bt_iniciar.click()
        self.assertEqual(bus.chamadas, [])

    def test_formatar_pela_janela(self, _):
        bus = BarramentoFalso()
        j = self.abrir(bus)
        j.cb_fs.setCurrentIndex(j.cb_fs.findData("exfat"))
        j.ed_rotulo.setText("Camera")
        ok = QMessageBox.StandardButton.Ok
        with (
            mock.patch.object(QMessageBox, "warning", return_value=ok) as aviso,
            mock.patch.object(QMessageBox, "information") as info,
        ):
            j.bt_iniciar.click()
            self.assertFalse(j.bt_fechar.isEnabled())  # não dá para fechar no meio
            self.esperar(j)
        self.assertIn("TODOS os dados", aviso.call_args.args[2])
        self.assertIn("Formatação concluída.", info.call_args.args[2])
        self.assertEqual(j.windowTitle(), "Formatar Camera (sdb)")
        self.assertEqual(j.cb_fs.currentText(), "FAT32 (Padrão)")  # volta aos padrões
        self.assertTrue(j.bt_fechar.isEnabled())

    def test_erro_aparece_para_o_usuario(self, _):
        j = self.abrir(BarramentoFalso(ocupado=True))
        ok = QMessageBox.StandardButton.Ok
        with (
            mock.patch.object(QMessageBox, "warning", return_value=ok),
            mock.patch.object(QMessageBox, "critical") as critico,
        ):
            j.bt_iniciar.click()
            self.esperar(j)
        self.assertIn("em uso", critico.call_args.args[2])
        self.assertTrue(j.bt_iniciar.isEnabled())


if __name__ == "__main__":
    unittest.main()
