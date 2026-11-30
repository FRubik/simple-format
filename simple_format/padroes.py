"""Regras puras (sem D-Bus nem Qt): sistemas de arquivos, padrões estilo Windows,
tamanhos de cluster, rótulos e argumentos extras para o mkfs."""

KiB = 1024
MiB = 1024 * KiB
GiB = 1024 * MiB

# Ordem = ordem no combo. 'tipo_part' é o tipo da partição MBR.
SISTEMAS = {
    "vfat": {
        "nome": "FAT32",
        "max_rotulo": 11,
        "tipo_part": "0x0c",
        "clusters": [512 << i for i in range(8)],
    },  # 512..64K
    "exfat": {
        "nome": "exFAT",
        "max_rotulo": 15,
        "tipo_part": "0x07",
        "clusters": [512 << i for i in range(17)],
    },  # 512..32M
    "ntfs": {
        "nome": "NTFS",
        "max_rotulo": 32,
        "tipo_part": "0x07",
        "clusters": [512 << i for i in range(13)],
    },  # 512..2M
    "ext4": {"nome": "ext4", "max_rotulo": 16, "tipo_part": "0x83", "clusters": [1024, 2048, 4096]},
}

# Limites de quantidade de clusters do FAT32 (abaixo disso o mkfs.fat recusa).
FAT32_MIN_CLUSTERS = 65525
FAT32_MAX_CLUSTERS = 0x0FFFFFF5

_PROIBIDOS_FAT = set('*?.,;:/\\|+=<>[]"')
_PROIBIDOS_WIN = set('*?/\\|<>:"')


def fs_padrao(tamanho: int) -> str:
    """Como o Windows: FAT32 até 32 GB, exFAT acima disso."""
    return "vfat" if tamanho <= 32 * GiB else "exfat"


def clusters_validos(fs: str, tamanho: int) -> list[int]:
    lista = SISTEMAS[fs]["clusters"]
    if fs == "vfat":
        lista = [c for c in lista if FAT32_MIN_CLUSTERS <= tamanho // c <= FAT32_MAX_CLUSTERS]
    return lista


def sistemas_disponiveis(tamanho: int) -> list[str]:
    """FAT32 some em unidades pequenas demais (ou grandes demais) para ele."""
    return [fs for fs in SISTEMAS if clusters_validos(fs, tamanho)]


def cluster_padrao(fs: str, tamanho: int) -> int:
    """Tabela de padrões do Windows; cai no válido mais próximo se preciso."""
    if fs == "vfat":
        if tamanho <= 8 * GiB:
            alvo = 4 * KiB
        elif tamanho <= 16 * GiB:
            alvo = 8 * KiB
        elif tamanho <= 32 * GiB:
            alvo = 16 * KiB
        else:
            alvo = 32 * KiB
    elif fs == "exfat":
        if tamanho <= 256 * MiB:
            alvo = 4 * KiB
        elif tamanho <= 32 * GiB:
            alvo = 32 * KiB
        else:
            alvo = 128 * KiB
    else:
        alvo = 4 * KiB
    validos = clusters_validos(fs, tamanho)
    if not validos:
        return alvo
    return min(validos, key=lambda c: abs(c.bit_length() - alvo.bit_length()))


def texto_tamanho(n: int) -> str:
    """'14,5 GB' — como o Windows: base 1024 com uma casa decimal."""
    for limite, sufixo in ((1024**4, "TB"), (GiB, "GB"), (MiB, "MB"), (KiB, "KB")):
        if n >= limite:
            return f"{n / limite:.1f}".replace(".", ",") + f" {sufixo}"
    return f"{n} bytes"


def texto_cluster(n: int) -> str:
    """'8192 bytes', '16 kilobytes' — como o Windows."""
    return f"{n} bytes" if n <= 8 * KiB else f"{n // KiB} kilobytes"


def limpar_rotulo(fs: str, texto: str) -> str:
    max_len = SISTEMAS[fs]["max_rotulo"]
    if fs == "vfat":
        texto = "".join(ch for ch in texto.upper() if ch not in _PROIBIDOS_FAT and ord(ch) < 128)
    elif fs in ("exfat", "ntfs"):
        texto = "".join(ch for ch in texto if ch not in _PROIBIDOS_WIN)
    texto = texto.strip()
    # ext4 limita em bytes; os outros contam caracteres
    if fs == "ext4":
        while len(texto.encode()) > max_len:
            texto = texto[:-1]
        return texto
    return texto[:max_len]


def mkfs_args(fs: str, cluster: int, setor: int = 512) -> list[str]:
    if fs == "vfat":
        return ["-F", "32", "-s", str(max(1, cluster // setor))]
    if fs in ("exfat", "ntfs"):
        return ["-c", str(cluster)]
    if fs == "ext4":
        return ["-b", str(cluster)]
    return []
