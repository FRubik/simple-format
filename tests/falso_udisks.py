"""Um UDisks em memória: o suficiente para exercitar listar/formatar/montar."""

from jeepney import DBusErrorResponse
from jeepney.low_level import Header, HeaderFields, Message, MessageType

from simple_format import udisks as u

GiB = 1024**3
BASE = "/org/freedesktop/UDisks2/block_devices/"
DRIVE = "/org/freedesktop/UDisks2/drives/Kingston_DataTraveler"
SSD = "/org/freedesktop/UDisks2/drives/Lexar_SSD"


def erro_dbus(nome, texto):
    hdr = Header("<", MessageType.error, 0, 1, 0, 1, {HeaderFields.error_name: nome})
    return DBusErrorResponse(Message(hdr, (texto,)))


def _bloco(dev, tamanho, drive, **extra):
    return {"Device": dev.encode() + b"\0", "Size": tamanho, "Drive": drive, "IdUsage": "", **extra}


def estado_inicial(tamanho=int(14.5 * GiB)):
    """Pendrive sdb com uma partição FAT32 montada + SSD do sistema."""
    return {
        DRIVE: {
            u.I_DRIVE: {
                "Vendor": "Kingston",
                "Model": "DataTraveler",
                "Removable": True,
                "ConnectionBus": "usb",
            }
        },
        SSD: {u.I_DRIVE: {"Vendor": "", "Model": "Lexar SSD", "Removable": False, "ConnectionBus": ""}},
        BASE + "sdb": {u.I_BLOCK: _bloco("/dev/sdb", tamanho, DRIVE), u.I_TABELA: {}},
        BASE + "sdb1": {
            u.I_BLOCK: _bloco(
                "/dev/sdb1", tamanho - 2**20, DRIVE, IdUsage="filesystem", IdType="vfat", IdLabel="PENDRIVE"
            ),
            u.I_PART: {"Table": BASE + "sdb"},
            u.I_FS: {"MountPoints": [b"/run/media/felipe/PENDRIVE\0"]},
        },
        BASE + "nvme0n1": {u.I_BLOCK: _bloco("/dev/nvme0n1", 1000 * GiB, SSD)},
        BASE + "nvme0n1p1": {
            u.I_BLOCK: _bloco("/dev/nvme0n1p1", GiB, SSD, IdUsage="filesystem", IdType="vfat"),
            u.I_PART: {"Table": BASE + "nvme0n1"},
            u.I_FS: {"MountPoints": [b"/boot\0"]},
        },
    }


class BarramentoFalso:
    def __init__(self, objs=None, ocupado=False):
        self.objs = objs if objs is not None else estado_inicial()
        self.ocupado = ocupado  # simula arquivo aberto na unidade
        self.chamadas = []

    def objetos(self):
        return self.objs

    def fechar(self):
        pass

    def chamar(self, caminho, interface, metodo, assinatura="", corpo=(), timeout=120.0):
        self.chamadas.append((caminho, metodo, corpo))
        o = self.objs
        if metodo == "Unmount":
            if self.ocupado:
                raise erro_dbus("org.freedesktop.UDisks2.Error.DeviceBusy", "target is busy")
            o[caminho][u.I_FS]["MountPoints"] = []
            return ()
        if metodo == "Format":  # nova tabela vazia: some com as partições
            for p in [p for p, i in o.items() if u.I_PART in i and i[u.I_PART]["Table"] == caminho]:
                del o[p]
            o[caminho][u.I_TABELA] = {}
            return ()
        if metodo == "CreatePartitionAndFormat":
            _, _, _tipo, _, _, fs, opcoes = corpo
            nome = o[caminho][u.I_BLOCK]["Device"].rstrip(b"\0").decode() + "1"
            novo = BASE + nome.removeprefix("/dev/")
            rot = opcoes["label"][1]
            o[novo] = {
                u.I_BLOCK: _bloco(
                    nome,
                    o[caminho][u.I_BLOCK]["Size"] - 2**20,
                    DRIVE,
                    IdUsage="filesystem",
                    IdType=fs,
                    IdLabel=rot,
                ),
                u.I_PART: {"Table": caminho},
                u.I_FS: {"MountPoints": []},
            }
            return (novo,)
        if metodo == "Mount":
            rot = o[caminho][u.I_BLOCK]["IdLabel"] or "disco"
            ponto = f"/run/media/felipe/{rot}"
            o[caminho][u.I_FS]["MountPoints"] = [ponto.encode() + b"\0"]
            return (ponto,)
        raise AssertionError(f"chamada inesperada: {metodo}")

    def metodos(self):
        return [m for _, m, _ in self.chamadas]
