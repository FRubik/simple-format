import unittest

from simple_format import padroes as p
from simple_format import udisks as u
from tests.falso_udisks import DRIVE, GiB, erro_dbus, estado_inicial


class TestPadroes(unittest.TestCase):
    def test_padroes_como_windows(self):
        pendrive16 = int(14.5 * GiB)
        self.assertEqual(p.texto_tamanho(pendrive16), "14,5 GB")
        self.assertEqual(p.fs_padrao(pendrive16), "vfat")
        self.assertEqual(p.texto_cluster(p.cluster_padrao("vfat", pendrive16)), "8192 bytes")
        self.assertEqual(p.fs_padrao(int(59.5 * GiB)), "exfat")
        self.assertEqual(p.cluster_padrao("exfat", int(59.5 * GiB)), 128 * 1024)
        self.assertEqual(p.cluster_padrao("ntfs", 500 * GiB), 4096)

    def test_fat32_some_em_unidade_minuscula(self):
        self.assertNotIn("vfat", p.sistemas_disponiveis(20 * p.MiB))
        self.assertIn("vfat", p.sistemas_disponiveis(256 * p.MiB))
        self.assertIn(p.cluster_padrao("vfat", 256 * p.MiB), p.clusters_validos("vfat", 256 * p.MiB))

    def test_clusters_fat32_respeitam_limites(self):
        for c in p.clusters_validos("vfat", 2 * GiB):
            self.assertGreaterEqual((2 * GiB) // c, p.FAT32_MIN_CLUSTERS)

    def test_texto_cluster(self):
        self.assertEqual(p.texto_cluster(4096), "4096 bytes")
        self.assertEqual(p.texto_cluster(16384), "16 kilobytes")
        self.assertEqual(p.texto_cluster(32 * p.MiB), "32768 kilobytes")

    def test_rotulos(self):
        self.assertEqual(p.limpar_rotulo("vfat", "meu pen.drive:2026"), "MEU PENDRIV")
        self.assertEqual(p.limpar_rotulo("vfat", "Câmera"), "CMERA")  # FAT só ASCII
        self.assertEqual(p.limpar_rotulo("exfat", 'Câmera*"Sala"'), "CâmeraSala")
        self.assertEqual(len(p.limpar_rotulo("exfat", "x" * 40)), 15)
        self.assertLessEqual(len(p.limpar_rotulo("ext4", "é" * 20).encode()), 16)

    def test_mkfs_args(self):
        self.assertEqual(p.mkfs_args("vfat", 8192), ["-F", "32", "-s", "16"])
        self.assertEqual(p.mkfs_args("vfat", 8192, setor=4096), ["-F", "32", "-s", "2"])
        self.assertEqual(p.mkfs_args("exfat", 131072), ["-c", "131072"])
        self.assertEqual(p.mkfs_args("ntfs", 4096), ["-c", "4096"])
        self.assertEqual(p.mkfs_args("ext4", 4096), ["-b", "4096"])


class TestListar(unittest.TestCase):
    def test_so_aparece_o_pendrive(self):
        (un,) = u.listar(estado_inicial())
        self.assertEqual(un.dispositivo, "/dev/sdb")
        self.assertEqual((un.rotulo, un.sistema, un.modelo), ("PENDRIVE", "vfat", "Kingston DataTraveler"))
        self.assertEqual(len(un.blocos), 2)
        self.assertEqual(un.descricao(), "PENDRIVE (sdb) — 14,5 GB — Kingston DataTraveler")

    def test_leitor_sem_cartao_nao_aparece(self):
        objs = estado_inicial()
        objs["/org/freedesktop/UDisks2/block_devices/sdb"][u.I_BLOCK]["Size"] = 0
        self.assertEqual(u.listar(objs), [])

    def test_removivel_montado_em_pasta_do_sistema_nao_aparece(self):
        objs = estado_inicial()
        objs["/org/freedesktop/UDisks2/block_devices/sdb1"][u.I_FS]["MountPoints"] = [b"/home\0"]
        self.assertEqual(u.listar(objs), [])

    def test_loop_so_com_opcao(self):
        objs = estado_inicial()
        objs["/org/freedesktop/UDisks2/block_devices/loop0"] = {
            u.I_BLOCK: {"Device": b"/dev/loop0\0", "Size": GiB, "Drive": "/"},
            u.I_LOOP: {},
        }
        self.assertEqual(len(u.listar(objs)), 1)
        self.assertEqual([x.nome for x in u.listar(objs, incluir_loop=True)], ["loop0", "sdb"])

    def test_progresso(self):
        objs = estado_inicial()
        un = u.listar(objs)[0]
        self.assertIsNone(u.progresso(objs, un))
        objs["/org/freedesktop/UDisks2/jobs/1"] = {
            u.I_JOB: {"Objects": [DRIVE], "ProgressValid": True, "Progress": 0.25}
        }
        self.assertEqual(u.progresso(objs, un), 0.25)

    def test_mensagens_de_erro(self):
        ocupado = erro_dbus("org.freedesktop.UDisks2.Error.DeviceBusy", "target is busy")
        self.assertIn("em uso", u.mensagem_erro(ocupado))
        cancelado = erro_dbus("org.freedesktop.UDisks2.Error.NotAuthorizedDismissed", "x")
        self.assertEqual(u.mensagem_erro(cancelado), "A autenticação foi cancelada.")
        outro = erro_dbus("org.freedesktop.UDisks2.Error.Failed", "mkfs falhou")
        self.assertEqual(u.mensagem_erro(outro), "mkfs falhou")


if __name__ == "__main__":
    unittest.main()
