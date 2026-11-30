"""Acesso ao UDisks2 pelo D-Bus do sistema (via jeepney, Python puro).

Sem root: o polkit autoriza e, se precisar, o agente do ambiente gráfico pede a
senha numa janela própria.
"""

import time
from dataclasses import dataclass, field
from pathlib import Path

from jeepney import DBusAddress, DBusErrorResponse, new_method_call
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import unwrap_msg

from . import padroes

SERVICO = "org.freedesktop.UDisks2"
RAIZ = "/org/freedesktop/UDisks2"
I_BLOCK = SERVICO + ".Block"
I_DRIVE = SERVICO + ".Drive"
I_PART = SERVICO + ".Partition"
I_TABELA = SERVICO + ".PartitionTable"
I_FS = SERVICO + ".Filesystem"
I_LOOP = SERVICO + ".Loop"
I_JOB = SERVICO + ".Job"

PREFIXOS_REMOVIVEIS = ("/run/media/", "/media/", "/mnt/")


class ErroFormatacao(Exception):
    pass


class Barramento:
    """Uma conexão com o D-Bus do sistema. Uma por thread."""

    def __init__(self):
        self.conn = open_dbus_connection(bus="SYSTEM")

    def chamar(self, caminho, interface, metodo, assinatura="", corpo=(), timeout=120.0):
        endereco = DBusAddress(caminho, bus_name=SERVICO, interface=interface)
        msg = new_method_call(endereco, metodo, assinatura, corpo)
        return unwrap_msg(self.conn.send_and_get_reply(msg, timeout=timeout))

    def objetos(self) -> dict:
        """{caminho: {interface: {propriedade: valor}}}, sem os wrappers de variant."""
        (brutos,) = self.chamar(RAIZ, "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        return {
            caminho: {iface: {k: v[1] for k, v in props.items()} for iface, props in ifaces.items()}
            for caminho, ifaces in brutos.items()
        }

    def fechar(self):
        self.conn.close()


def _texto(valor) -> str:
    """Strings 'ay' do UDisks vêm como bytes terminados em \\0."""
    return bytes(valor).rstrip(b"\0").decode(errors="replace")


@dataclass
class Unidade:
    objeto: str  # objeto D-Bus do bloco inteiro (/dev/sdX)
    dispositivo: str  # /dev/sdX
    tamanho: int
    modelo: str
    drive: str  # objeto D-Bus do Drive ('/' para loop)
    rotulo: str = ""
    sistema: str = ""
    blocos: list = field(default_factory=list)  # bloco inteiro + partições

    @property
    def nome(self) -> str:
        return self.dispositivo.removeprefix("/dev/")

    def descricao(self) -> str:
        rot = self.rotulo or "Sem rótulo"
        return f"{rot} ({self.nome}) — {padroes.texto_tamanho(self.tamanho)} — {self.modelo}"


def _removivel(drv: dict) -> bool:
    return bool(drv.get("Removable") or drv.get("MediaRemovable")) or drv.get("ConnectionBus") in (
        "usb",
        "sdio",
    )


def listar(objs: dict, incluir_loop: bool = False) -> list[Unidade]:
    """Unidades removíveis com mídia, a partir de `Barramento.objetos()`."""
    unidades = []
    for caminho, ifaces in objs.items():
        blk = ifaces.get(I_BLOCK)
        if blk is None or I_PART in ifaces or int(blk.get("Size", 0)) == 0:
            continue
        drive_obj = blk.get("Drive", "/")
        if I_LOOP in ifaces:
            if not incluir_loop:
                continue
            modelo = "Imagem de disco (loop)"
        else:
            drv = objs.get(drive_obj, {}).get(I_DRIVE)
            if drv is None or not _removivel(drv):
                continue
            partes = (drv.get("Vendor", "").strip(), drv.get("Model", "").strip())
            modelo = " ".join(x for x in partes if x) or "Disco removível"

        blocos = [caminho] + sorted(
            p for p, i in objs.items() if I_PART in i and i[I_PART].get("Table") == caminho
        )
        # Segurança: nunca oferecer um disco com algo montado fora de /run/media etc.
        montagens = [_texto(mp) for b in blocos for mp in objs[b].get(I_FS, {}).get("MountPoints", [])]
        if any(not m.startswith(PREFIXOS_REMOVIVEIS) for m in montagens):
            continue

        u = Unidade(
            objeto=caminho,
            dispositivo=_texto(blk["Device"]),
            tamanho=int(blk["Size"]),
            modelo=modelo,
            drive=drive_obj,
            blocos=blocos,
        )
        for b in blocos:  # rótulo/sistema do primeiro volume que tiver
            bb = objs[b][I_BLOCK]
            if bb.get("IdUsage") == "filesystem":
                u.rotulo, u.sistema = bb.get("IdLabel", ""), bb.get("IdType", "")
                break
        unidades.append(u)
    unidades.sort(key=lambda x: x.dispositivo)
    return unidades


def progresso(objs: dict, unidade: Unidade):
    """Fração 0..1 do job em andamento na unidade, ou None se não houver medida."""
    alvos = set(unidade.blocos) | {unidade.drive}
    for ifaces in objs.values():
        job = ifaces.get(I_JOB)
        if job and alvos & set(job.get("Objects", [])) and job.get("ProgressValid"):
            return float(job["Progress"])
    return None


def mensagem_erro(erro: DBusErrorResponse) -> str:
    nome = erro.name or ""
    msg = str(erro.data[0]) if erro.data else nome
    if nome.endswith("DeviceBusy") or "target is busy" in msg:
        return (
            "A unidade está em uso. Feche os arquivos e programas que estejam "
            "usando o dispositivo e tente de novo."
        )
    if nome.endswith("NotAuthorizedDismissed"):
        return "A autenticação foi cancelada."
    if nome.endswith(("NotAuthorized", "NotAuthorizedCanObtain")):
        return "Sem permissão para formatar esta unidade."
    return msg


def _esperar(bus, caminho, interface, segundos=10.0):
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if interface in bus.objetos().get(caminho, {}):
            return
        time.sleep(0.2)
    raise ErroFormatacao("O dispositivo não respondeu depois da formatação.")


def setor_logico(dispositivo: str) -> int:
    try:
        nome = Path(dispositivo).name
        return int(Path(f"/sys/block/{nome}/queue/logical_block_size").read_text())
    except (OSError, ValueError):
        return 512


def formatar(bus, unidade: Unidade, fs: str, rotulo: str, cluster: int, rapida: bool) -> str | None:
    """Apaga a unidade inteira e deixa uma tabela MBR com uma partição só,
    formatada em `fs`. Retorna o ponto de montagem (ou None)."""
    try:
        objs = bus.objetos()
        for b in unidade.blocos:  # 1) desmontar tudo
            if objs.get(b, {}).get(I_FS, {}).get("MountPoints"):
                bus.chamar(b, I_FS, "Unmount", "a{sv}", ({},))

        # 2) nova tabela de partições (formatação completa = zera o disco todo)
        opcoes = {} if rapida else {"erase": ("s", "zero")}
        bus.chamar(unidade.objeto, I_BLOCK, "Format", "sa{sv}", ("dos", opcoes), timeout=None)

        # 3) uma partição ocupando tudo (tamanho 0 = máximo), já formatada
        args = padroes.mkfs_args(fs, cluster, setor_logico(unidade.dispositivo))
        opcoes_fs = {
            "label": ("s", rotulo),
            "mkfs-args": ("as", args),
            "take-ownership": ("b", fs == "ext4"),
        }
        _esperar(bus, unidade.objeto, I_TABELA)
        (part,) = bus.chamar(
            unidade.objeto,
            I_TABELA,
            "CreatePartitionAndFormat",
            "ttssa{sv}sa{sv}",
            (0, 0, padroes.SISTEMAS[fs]["tipo_part"], "", {}, fs, opcoes_fs),
            timeout=None,
        )

        # 4) montar de volta, como o Windows deixa a unidade pronta para uso
        try:
            _esperar(bus, part, I_FS)
            (montagem,) = bus.chamar(part, I_FS, "Mount", "a{sv}", ({},))
            return montagem
        except (DBusErrorResponse, ErroFormatacao):
            return None
    except DBusErrorResponse as e:
        raise ErroFormatacao(mensagem_erro(e)) from e
