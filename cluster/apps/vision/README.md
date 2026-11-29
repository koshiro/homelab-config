# Visión AI (namespace `vision`)

Plan completo, decisiones y fases: [`docs/PLAN-VISION.md`](../../../docs/PLAN-VISION.md). Hoy: video, detección de
`dog`/`cat` y aviso con foto por Telegram (bot de Alertmanager).

| Pieza | Detalle |
|---|---|
| Frigate | `https://192.168.1.131:30871` (certificado autofirmado). Clave inicial de `admin`: `kubectl -n vision logs deploy/frigate \| grep -A3 -i password`; cambiarla al entrar |
| Config | `frigate-config.yml` (git manda: la UI no persiste cambios de configuración) |
| Modelo | initContainer `modelo` → `exportar-modelo.sh`, una vez, queda en el PVC |
| Avisos | `avisador.py`: consulta la API de Frigate cada 2 s, un aviso por cámara y etiqueta cada `ENFRIAMIENTO_S` |

| | |
|---|---|
| RTSP en la LAN | `rtsp://vision:<clave>@192.168.1.15:30854/cam_bano_gatos` |
| RTSP en el cluster | `go2rtc.vision.svc.cluster.local:8554` |
| API (snapshots) | `go2rtc.vision.svc.cluster.local:1984` y `<IP del nodo>:1984` (hostNetwork), usuario `vision` |
| Claves | `secret.sops.yaml`; copia en el Mac: `~/.config/vision-homelab/credenciales.env` |

La cámara (`chuangmi.camera.ipc009`, firmware original, `192.168.1.8`: reservar en el router) necesita **internet** en
cada conexión para pedir las claves a Xiaomi.

**No enviar audio a esta cámara:** go2rtc (1.9.15 y master, 2026-11-28) no lo implementa para `TUTK/25` y **se cae**
(`panic` en `Session16.SessionWrite`, porque `Session25.SendFrameData` devuelve `nil`).

## Agregar una cámara
1. Línea en `streams:` (`sops cluster/apps/vision/secret.sops.yaml`).
2. Subir la anotación `vision/config` en `go2rtc.yml`, PR y merge.

El token de la cuenta Xiaomi está en el mismo Secret. Si expira: iniciar sesión en un go2rtc local
(`/add.html`) y copiar el bloque `xiaomi:`.
