# simple-format

*[Read in English](README.md)*

Um formatador bem simples de pendrives e cartões de memória para Linux, no
molde da janela **Formatar** do Windows: escolha a unidade, deixe os padrões e
clique em **Iniciar**. Sem editor de partições, sem jargão.

![Janela principal](assets/prints/janela.png)

## O que faz

- Lista só **unidades removíveis** (pendrives, cartões SD) e atualiza a lista
  quando uma é conectada ou removida. Um disco com qualquer coisa montada fora
  de `/run/media`, `/media` ou `/mnt` nunca aparece, então o disco do sistema
  fica de fora.
- Padrões como os do Windows: **FAT32** até 32 GB, **exFAT** acima disso, com o
  tamanho de unidade de alocação que o Windows escolheria. NTFS e ext4 também
  estão disponíveis.
- O rótulo do volume se ajusta ao que o sistema de arquivos aceita (FAT32: 11
  caracteres, maiúsculas).
- A formatação **refaz a unidade inteira**: tabela de partições MBR nova, com
  uma partição ocupando tudo. Isso também resolve pendrive que ficou "pequeno"
  depois de gravar uma ISO.
- Desmarque **Formatação Rápida** para zerar a unidade inteira antes (a barra
  mostra a porcentagem).
- No fim, o volume novo já fica montado, pronto para usar.

Tudo passa pelo **UDisks2** via D-Bus: nada de `sudo`. Se o sistema pedir
senha, o polkit mostra a janela dele.

## Requisitos

- Linux com o **UDisks2** rodando (padrão no KDE, GNOME e na maioria dos ambientes)
- Python 3.12+, **PyQt6** e **jeepney** (D-Bus em Python puro)
- Os mkfs dos sistemas de arquivos que você for usar: `dosfstools` (FAT32),
  `exfatprogs` (exFAT), `ntfs-3g` (NTFS), `e2fsprogs` (ext4)

No Arch: `sudo pacman -S python-pyqt6 python-jeepney udisks2 dosfstools exfatprogs ntfs-3g`

## Instalar e rodar

```bash
uv tool install git+https://github.com/FRubik/simple-format
simple-format              # ou: simple-format /dev/sdb  (já vem selecionado)
```

Ou direto de um clone, com PyQt6 e jeepney da distribuição:

```bash
git clone https://github.com/FRubik/simple-format && cd simple-format
python3 -m simple_format
```

Para ter o atalho no menu, copie [`packaging/simple-format.desktop`](packaging/simple-format.desktop)
para `~/.local/share/applications/` (ele chama o comando `simple-format`).

## Testes

```bash
python3 -m unittest -v
```

A suíte não toca em disco nenhum: um UDisks falso em memória
([`tests/falso_udisks.py`](tests/falso_udisks.py)) cobre o fluxo inteiro de
formatação e a janela. Ela também roda o Ruff (lint + formatação).

Para testar num pendrive **de verdade** (que será **todo apagado**):

```bash
SIMPLE_FORMAT_TEST_DEVICE=/dev/sdX python3 -m unittest tests.test_dispositivo_real -v
```

Os prints são gerados a partir da janela de verdade com uma unidade simulada:
`python3 scripts/gerar_prints.py`.

## Licença

[MIT](LICENSE)
