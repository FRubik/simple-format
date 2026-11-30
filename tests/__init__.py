import os

# Interface sem janela de verdade (roda em terminal e sem sessão gráfica)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
