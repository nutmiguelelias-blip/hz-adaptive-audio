"""wandb de mentira: el código de Moliner (igual que el de BABE-2) importa wandb (un servicio que sube resultados a internet). Este módulo
lo reemplaza y no hace nada, para que nada salga de la computadora."""
def init(*a, **k):
    raise RuntimeError("wandb está apagado a propósito")
def log(*a, **k):
    pass
class Audio:
    def __init__(self, *a, **k):
        pass
class Image(Audio):
    pass
class Plotly(Audio):
    pass
