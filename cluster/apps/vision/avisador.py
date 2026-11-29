"""Avisa por Telegram, con foto, cada detección de Frigate. Solo biblioteca estándar.

Provisorio: lo reemplaza Home Assistant en la fase 3 (docs/PLAN-VISION.md).
"""
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

FRIGATE = os.environ.get("FRIGATE_URL", "http://frigate.vision.svc.cluster.local:5000")
ETIQUETAS = os.environ.get("ETIQUETAS", "dog,cat")
ENFRIAMIENTO = int(os.environ.get("ENFRIAMIENTO_S", "60"))
INTERVALO = 2
NOMBRES = {"dog": "🐕 Perro", "cat": "🐈 Gato"}


def pendientes(eventos, avisados, ultimo, ahora):
    """Eventos a avisar, del más antiguo al más nuevo, con un aviso por cámara y etiqueta cada ENFRIAMIENTO s."""
    salida = []
    for e in sorted(eventos, key=lambda e: e["start_time"]):
        if e["id"] in avisados or not e.get("has_snapshot"):
            continue
        clave = (e["camera"], e["label"])
        if ahora - ultimo.get(clave, 0) < ENFRIAMIENTO:
            avisados[e["id"]] = ahora
            continue
        ultimo[clave] = ahora
        salida.append(e)
    return salida


def leer(url):
    with urllib.request.urlopen(url, timeout=15) as r:
        return r.read()


def enviar_foto(texto, foto):
    borde = uuid.uuid4().hex
    cuerpo = b""
    for campo, valor in (("chat_id", os.environ["CHAT_ID"]), ("caption", texto)):
        cuerpo += f'--{borde}\r\nContent-Disposition: form-data; name="{campo}"\r\n\r\n{valor}\r\n'.encode()
    cuerpo += (f'--{borde}\r\nContent-Disposition: form-data; name="photo"; filename="foto.jpg"\r\n'
               "Content-Type: image/jpeg\r\n\r\n").encode() + foto + f"\r\n--{borde}--\r\n".encode()
    pedido = urllib.request.Request(
        f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/sendPhoto", cuerpo,
        {"Content-Type": f"multipart/form-data; boundary={borde}"})
    urllib.request.urlopen(pedido, timeout=30).close()


def main():
    inicio = time.time()
    avisados, ultimo = {}, {}
    print("avisador activo", flush=True)
    while True:
        try:
            ahora = time.time()
            consulta = urllib.parse.urlencode(
                {"labels": ETIQUETAS, "after": max(inicio, ahora - 600), "has_snapshot": 1, "limit": 50})
            for e in pendientes(json.loads(leer(f"{FRIGATE}/api/events?{consulta}")), avisados, ultimo, ahora):
                foto = leer(f"{FRIGATE}/api/events/{e['id']}/snapshot.jpg?bbox=1")
                hora = time.strftime("%H:%M:%S", time.localtime(e["start_time"]))
                enviar_foto(f"{NOMBRES.get(e['label'], e['label'])} detectado en {e['camera']} a las {hora}", foto)
                avisados[e["id"]] = ahora
                print(f"aviso {e['label']} {e['id']} (demora {time.time() - e['start_time']:.1f} s)", flush=True)
            for i in [i for i, t in avisados.items() if ahora - t > 3600]:
                del avisados[i]
            open("/tmp/vivo", "w").close()
        except Exception as error:  # Frigate o Telegram caídos: reintentar. No imprimir URLs (llevan el token)
            print(f"error: {type(error).__name__} {getattr(error, 'code', '')}", flush=True)
            ultimo.clear()
        time.sleep(INTERVALO)


if __name__ == "__main__":
    main()
