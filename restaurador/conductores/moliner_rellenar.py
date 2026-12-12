"""Rellena huecos con el modelo de Moliner y Välimäki (repositorio MIT con archivos internos de NVIDIA
bajo CC BY-NC-SA 4.0, entre ellos utils/dnnlib, que se importa aquí; ver TERCEROS.md). Pide no usar internet.
Lee cada <caso>.moliner-entrada.npz (audio a 22,05 kHz con el hueco en cero + su máscara) y escribe
<caso>.moliner-salida.npz con la predicción. Uso: python -B moliner_rellenar.py <carpeta> <modelo.pt> [xi]
xi = fuerza de la «guía de restauración» (0,25 en el artículo). Con xi = 0 no hace falta derivar la red y
usa mucha menos memoria de video (solo se pega a los datos conocidos en cada paso)."""
import os
import sys
import time
from pathlib import Path

MIO = Path(__file__).resolve().parent
CODIGO = MIO.parent / "moliner-codigo"
sys.path.insert(0, str(MIO))                  # primero: el wandb de mentira
sys.path.insert(1, str(CODIGO))
os.environ["WANDB_MODE"] = "disabled"
os.environ["HF_HUB_OFFLINE"] = "1"           # que las librerías de Hugging Face no intenten bajar nada
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import wandb                                  # noqa: E402
assert Path(wandb.__file__).resolve().parent == MIO

import numpy as np                            # noqa: E402
import torch                                  # noqa: E402
from hydra import compose, initialize_config_dir   # noqa: E402
import utils.setup as setup                   # noqa: E402
import utils.training_utils as t_utils        # noqa: E402
import utils.dnnlib as dnnlib                 # noqa: E402

carpeta, modelo = Path(sys.argv[1]), sys.argv[2]
xi = float(sys.argv[3]) if len(sys.argv) > 3 else 0.25
with initialize_config_dir(config_dir=str(CODIGO / "conf"), version_base=None):
    args = compose(config_name="conf", overrides=[
        "dset=maestro_allyears", "exp=maestro22k_8s", "network=paper_1912_unet_cqt_oct_attention_adaLN_2",
        "tester=inpainting_tester", f"tester.checkpoint={modelo}", f"tester.posterior_sampling.xi={xi}"])
dispositivo = torch.device("cuda" if torch.cuda.is_available() else "cpu")
args.exp.model_dir = str(MIO / "experimento")
diff_params = setup.setup_diff_parameters(args)
red = setup.setup_network(args, dispositivo)
# El modelo trae su configuración de omegaconf. Se permiten SOLO las clases que una revisión previa del
# archivo encontró adentro (estructuras de datos, nada que ejecute órdenes).
import collections, typing                                  # noqa: E402
from omegaconf.base import ContainerMetadata, Metadata      # noqa: E402
from omegaconf.dictconfig import DictConfig                 # noqa: E402
from omegaconf.listconfig import ListConfig                 # noqa: E402
from omegaconf.nodes import AnyNode                         # noqa: E402
torch.serialization.add_safe_globals([ContainerMetadata, Metadata, DictConfig, ListConfig, AnyNode,
                                      collections.defaultdict, dict, list, int, typing.Any])
estado = torch.load(modelo, map_location=dispositivo, weights_only=True)   # sin pickles ejecutables
t_utils.load_state_dict(estado, ema=red)
red.eval()
muestreador = dnnlib.call_func_by_name(func_name=args.tester.sampler_callable, model=red,
                                       diff_params=diff_params, args=args, rid=False)
for entrada in sorted(carpeta.glob("*.moliner-entrada.npz")):
    salida = entrada.with_name(entrada.name.replace("-entrada", "-salida"))    # solo el nombre, no la carpeta
    if salida.exists():
        continue
    d = np.load(entrada)
    y = torch.tensor(d["y"], dtype=torch.float32, device=dispositivo)[None]
    m = torch.tensor(d["mascara"], dtype=torch.float32, device=dispositivo)[None]
    t0 = time.time()
    pred = muestreador.predict_inpainting(y * m, m)
    pred = pred.detach().cpu().numpy()[0]
    np.savez(salida, pred=pred, v0=d["v0"], xi=xi, segundos=time.time() - t0)
    print(entrada.name, "listo en", round(time.time() - t0), "s", flush=True)
