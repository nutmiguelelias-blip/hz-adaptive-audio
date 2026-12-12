"""Rellena los cortes que preparó huecos_ia.py con AIDD (Dror, Shoham y coautores, MIT). Pide no usar internet.

El repositorio oficial de AIDD no trae el módulo `eval` ni `config.yaml`; este archivo los reemplaza:
  - la configuración se arma con configs/config.yaml + model=small (el modelo bajado tiene 12 bloques de 768,
    igual que configs/model/small.yaml);
  - las fichas se sacan con WavTokenizer «medium music_audio» (el que pide run_infer.py por defecto).

Para cada caso de <carpeta>/casos.json: toma 4 s (300 fichas) del audio de entrada alrededor del hueco a 24 kHz, borra
las fichas que tocan el hueco (más una de margen a cada lado), las regenera con difusión discreta y
decodifica. Guarda <caso>.aidd-salida.npz con el audio a 24 kHz y dónde empieza la ventana.
Uso: python -B aidd_rellenar.py <carpeta> <checkpoint_maestro.pth> <tokenizador.ckpt> <config.yaml> [pasos]
"""
import _codecs
import json
import sys
import time
from pathlib import Path

import os
os.environ["WANDB_MODE"] = "disabled"
os.environ["HF_HUB_OFFLINE"] = "1"               # que las librerías de Hugging Face no intenten bajar nada
os.environ["TRANSFORMERS_OFFLINE"] = "1"

MIO = Path(__file__).resolve().parent
CODIGO = MIO.parent / "aidd-codigo"
sys.path.insert(0, str(MIO))                      # el wandb de mentira, por si algo lo importa
sys.path.insert(1, str(CODIGO))
sys.path.insert(2, str(CODIGO / "tokenizer"))

import numpy as np                                # noqa: E402
import soundfile as sf                            # noqa: E402
import torch                                      # noqa: E402
import torchaudio                                 # noqa: E402
from omegaconf import OmegaConf                   # noqa: E402

import core.utils.graph_lib as graph_lib          # noqa: E402
import core.utils.noise_lib as noise_lib          # noqa: E402
import core.samplers.sampling as sampling         # noqa: E402
from core.models import SEDD                      # noqa: E402
from core.models.ema import ExponentialMovingAverage   # noqa: E402
from decoder.pretrained import WavTokenizer       # noqa: E402

HZ_T, FICHAS_S, VENTANA = 24000, 75, 300          # 300 fichas = 4 s

carpeta, modelo, tok_ckpt, tok_cfg = map(Path, sys.argv[1:5])
pasos = int(sys.argv[5]) if len(sys.argv) > 5 else 1024
disp = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# 1. el modelo de difusión, leído en modo seguro (solo tensores y números de numpy)
cfg = OmegaConf.merge(OmegaConf.load(CODIGO / "configs" / "config.yaml"),
                      {"model": OmegaConf.load(CODIGO / "configs" / "model" / "small.yaml")})
_nucleo = getattr(np, "_core", None) or np.core           # numpy 2 lo llama _core; numpy 1, core
torch.serialization.add_safe_globals([_nucleo.multiarray.scalar, np.dtype, _codecs.encode,
                                      type(np.dtype("float64"))])
estado = torch.load(modelo, map_location=disp, weights_only=True)
red = SEDD(cfg).to(disp)
red.load_state_dict(estado["model"])
ema = ExponentialMovingAverage(red.parameters(), decay=cfg.training.ema)
ema.load_state_dict(estado["ema"])
ema.copy_to(red.parameters())                     # se usan los pesos promediados (EMA), como en el original
red.eval()
grafo, ruido = graph_lib.get_graph(cfg, disp), noise_lib.get_noise(cfg).to(disp)

# 2. el tokenizador
tok = WavTokenizer.from_pretrained0802(str(tok_cfg), str(tok_ckpt)).to(disp)
banda = torch.tensor([0], device=disp)

casos = json.loads((carpeta / "casos.json").read_text(encoding="utf-8"))
for c in casos:
    salida = carpeta / f"{c['caso']}.aidd-salida.npz"
    if salida.exists():
        continue
    t0 = time.time()
    verdad, hz = sf.read(carpeta / f"{c['grabacion'][:2]}-verdad.wav")
    x = torchaudio.functional.resample(torch.tensor(verdad, dtype=torch.float32), hz, HZ_T)
    # ventana de 300 fichas centrada en el hueco (alineada a fichas de 320 muestras)
    g0 = c["inicio"] * HZ_T / hz
    gn = c["largo"] * HZ_T / hz
    f0 = int(g0 // 320) - 1                        # primera ficha que toca el hueco, con 1 de margen
    f1 = int(np.ceil((g0 + gn) / 320)) + 1         # una pasada la última
    w0 = max(0, (f0 + f1) // 2 - VENTANA // 2)
    trozo = x[w0 * 320:(w0 + VENTANA) * 320]
    with torch.no_grad():
        _, codigos = tok.encode_infer(trozo[None].to(disp), bandwidth_id=banda)
    fichas = codigos.view(1, -1)[:, :VENTANA].to(disp)
    largo = fichas.shape[-1]
    mascara = torch.zeros(largo, dtype=torch.bool, device=disp)
    mascara[f0 - w0:f1 - w0] = True

    def proyectar(z, _m=mascara, _f=fichas):
        z[:, ~_m] = _f[0, ~_m].unsqueeze(0).repeat(z.size(0), 1)    # lo conocido no se toca
        return z

    muestrear = sampling.get_pc_sampler(grafo, ruido, (1, largo), "analytic", pasos, device=disp, proj_fun=proyectar)
    with torch.no_grad():
        nuevas = proyectar(muestrear(red))
        audio = tok.decode(tok.codes_to_features(nuevas[None]), bandwidth_id=banda)
    pred = torch.clamp(audio[0], -1, 1).float().cpu().numpy()
    np.savez(salida, pred=pred, inicio_24k=w0 * 320, hz=HZ_T, fichas_borradas=int(f1 - f0), pasos=pasos,
             segundos=time.time() - t0)
    print(c["caso"], "listo en", round(time.time() - t0), "s;", int(f1 - f0), "fichas borradas", flush=True)
