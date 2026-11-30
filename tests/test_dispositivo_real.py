"""Formata um dispositivo DE VERDADE. Só roda se você indicar qual:

    SIMPLE_FORMAT_TEST_DEVICE=/dev/sdX python3 -m unittest tests.test_dispositivo_real -v

TUDO no dispositivo é apagado. Confere o sistema de arquivos, o rótulo e o
tamanho de cluster que o sistema montado informa.
"""

import os
import unittest

from simple_format import udisks as u

ALVO = os.environ.get("SIMPLE_FORMAT_TEST_DEVICE")


@unittest.skipUnless(ALVO, "defina SIMPLE_FORMAT_TEST_DEVICE=/dev/sdX para testar num pendrive real")
class TestDispositivoReal(unittest.TestCase):
    def setUp(self):
        self.bus = u.Barramento()
        self.addCleanup(self.bus.fechar)

    def unidade(self):
        achadas = [x for x in u.listar(self.bus.objetos()) if x.dispositivo == ALVO]
        self.assertTrue(achadas, f"{ALVO} não está na lista de unidades removíveis")
        return achadas[0]

    def formatar_e_conferir(self, fs, rotulo, cluster):
        ponto = u.formatar(self.bus, self.unidade(), fs, rotulo, cluster, rapida=True)
        self.assertTrue(ponto, "a unidade não foi montada depois de formatar")
        un = self.unidade()
        self.assertEqual((un.sistema, un.rotulo), (fs, rotulo))
        self.assertEqual(len(un.blocos), 2, "devia sobrar exatamente uma partição")
        self.assertEqual(os.statvfs(ponto).f_bsize, cluster, "tamanho de cluster não foi aplicado")

    def test_fat32_com_cluster_escolhido(self):
        self.formatar_e_conferir("vfat", "TESTE", 16384)

    def test_exfat_com_cluster_escolhido(self):
        self.formatar_e_conferir("exfat", "Teste", 65536)


if __name__ == "__main__":
    unittest.main()
