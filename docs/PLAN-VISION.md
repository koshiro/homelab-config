# Plan: visión AI centralizada en el homelab

Estado al 2026-11-29: go2rtc en producción; se adelanta Frigate con detección de `dog`/`cat` y un aviso provisorio por
Telegram (`avisador.py`), sin Mosquitto ni Home Assistant todavía. Primer caso de uso: avisar con un sonido cuando la perra se acerque al baño
de los gatos. Debe poder sumar cámaras y alertas.

## 1. Resumen de la recomendación

Adoptar piezas maduras y no escribir un servicio propio todavía:

```
Cámara(s) ──P2P──▶ go2rtc ──RTSP──▶ Frigate (GPU, node-1) ──MQTT──▶ Home Assistant ──▶ sonido (parlante ESP32)
                     ▲                 │ grabaciones                 (reglas)     ├──▶ Telegram con foto
           nube Xiaomi (claves)        ▼                                          └──▶ otras alertas
                                  NFS homelab-storage
```

| Capa | Elección | Descartado y motivo |
|---|---|---|
| Ingreso de video | **go2rtc 1.9.15 aparte** | El integrado en Frigate 0.18.3 es 1.9.14; separado, un cambio de cámara no reinicia la IA y el token Xiaomi queda aislado |
| Detección | **Frigate 0.18.3** (MIT), imagen `-tensorrt`, detector ONNX | Script propio con YOLO: habría que rehacer zonas, seguimiento, grabación y revisión |
| Modelo | **YOLOv9-s 320** (pesos GPL-3.0, uso personal) con clases COCO `dog` y `cat` | RF-DETR Nano (Apache-2.0): alternativa si importa la licencia; Ultralytics: AGPL-3.0 |
| Mensajería | **Mosquitto interno** nuevo en `vision` | El broker `mqtt` está abierto a internet para Meshtastic: no mezclar con algo que dispara acciones |
| Reglas y alertas | **Home Assistant** (contenedor) | Node-RED: menos integraciones listas. Servicio propio: más control, pero es construir lo que HA ya trae. Avisos de Frigate solos: no ejecutan acciones |
| Acceso | Tailnet / NodePort, nada público | Ingress público: no hace falta para el prototipo |

## 2. Lo verificado en este homelab

| Dato | Valor | Cómo |
|---|---|---|
| Video | H.265 1920×1088, 20 fps, audio PCMA 8 kHz, fotograma clave cada 3 s | ffprobe, go2rtc local |
| Bitrate de video | ~0,67 Mb/s ≈ 7 GB/día | **una** muestra de 30 s de noche; de día o con movimiento será mayor |
| Protocolo | `tutk+udp`; go2rtc anuncia canal de audio hacia la cámara | API de go2rtc |
| GPU node-1 | RTX 3070, **5,2 de 8 GB ocupados** en reposo por un proceso que no es un modelo de Ollama (probablemente ComfyUI, sin confirmar) | nvidia-smi |
| RAM node-1 | 75 % usada; requests 73 % | kubectl |
| CPU | AVX/AVX2 presentes (requisito de la clasificación propia de Frigate) | /proc/cpuinfo |
| Disco | `homelab-storage` con 4,6 TB libres | zfs list |

## 3. Riesgos, en orden

1. **Estabilidad.** La documentación de go2rtc dice que `cs2` funciona bien y `tutk` «terriblemente», y esta cámara
   usa `tutk`. Desde la red de pods no conecta (timeout UDP): requiere `hostNetwork`. Medir 48 h antes de construir
   encima. Plan B: firmware por UART (RTSP nativo, hay que abrir la cámara).
   **Parlante de la cámara: descartado** (probado 2026-11-28; go2rtc se cae al enviar audio, `TUTK/25` sin
   implementar). El sonido sale de un parlante ESP32 (ESPHome) junto al baño, que además no depende de la nube.
2. **VRAM sin aislar.** Frigate comparte GPU con ComfyUI, Ollama y Plex; un trabajo grande puede dejarlo sin memoria y
   sin detección. Mitigar: `--reserve-vram` en ComfyUI, alerta si Frigate deja de inferir, y medir su consumo real
   (no publicado). Si no basta: acelerador dedicado (Hailo o Coral).
3. **Nube.** Sin internet o con el token vencido no hay video.
4. **Proxmox.** Todo corre en workers: si pve se apaga, no hay sistema. Aceptable en un prototipo.
5. **Confundir gato con perro**, sobre todo en infrarrojo. Medir con clips reales antes de activar el sonido.
6. **Latencia** desde que entra a la zona hasta el sonido: sin medir. Meta: menos de 5 s.

## 4. Diseño del caso «perra y baño de gatos»

- Cámara **fija** (apagar el seguimiento de movimiento en Mi Home; no hay control PTZ por este camino), a la altura que
  permita ver el piso frente a la puerta.
- Dos zonas en Frigate: `aproximacion` (aviso suave) y `puerta` (alerta). La zona se evalúa con el centro inferior de
  la caja detectada. Empezar con `inertia: 3` y `loitering_time` de 1–2 s.
- Regla en Home Assistant: `dog` en la zona → sonido; enfriamiento de 30–60 s; máximo de activaciones por hora;
  interruptor para desactivar; aviso a Telegram con foto.
- Si no hay otros perros, la clase `dog` basta. La clasificación propia de Frigate (MobileNetV2) solo hace falta para
  distinguir individuos.

### Sobre el disuasivo

- Los **gatos oyen el mismo sonido** y puede alejarlos de su arenero. Usar un parlante dirigido, volumen bajo y vigilar
  que sigan usando el baño.
- Probar primero una **orden grabada conocida** («¡fuera!») y premiar cuando se aleja: un ruido molesto suele perder
  efecto o generar miedo.
- Lo más barato y fiable puede ser una **barrera física** con paso para gatos; la cámara serviría para medir.
- **E-collar: no automatizarlo.** Un falso positivo castiga a la perra (o responde a un gato) sin que nadie lo vea, y
  sociedades veterinarias (AVSAB 2021, ESVCE) rechazan estos collares por miedo y ansiedad. Si se evalúa como segunda
  alternativa: solo vibración o tono, disparado por una persona desde un botón de Telegram, idealmente con orientación
  de un veterinario o etólogo.

### Medir si funciona

1. Una semana **sin sonido**: acercamientos por día (línea base) y revisión de falsos positivos/negativos.
2. Dos semanas con sonido: % de veces que se aleja en 10 s, acercamientos por día, tendencia (habituación).
3. Criterio para activar: ≥ 95 % de precisión en `dog` sobre ≥ 100 eventos revisados, y ningún disparo por gato en una
   semana.

## 5. Escalar: más cámaras y alertas

- **Cámara nueva:** un stream en go2rtc, un bloque en Frigate (detección a 5 fps en baja resolución) y sus zonas.
  Preferir cámaras con RTSP/ONVIF local y substream para no depender de nubes.
- **Capacidad:** la página de hardware de Frigate da ~8 ms por inferencia (YOLOv9-s 320, RTX 3070). Alcanza para
  varias cámaras; el límite probable es la VRAM, a medir al sumar la segunda.
- **Alerta nueva:** una automatización en HA (zona + objeto + horario → acción), versionada como YAML en el repo.
- **Servicio propio** solo si aparece lógica que HA no exprese bien (correlación entre cámaras, modelos propios,
  historial en Postgres): se suscribe al mismo MQTT sin tocar lo demás.

## 6. Recursos y datos

| Componente | Nodo | RAM (estimada) | Estado |
|---|---|---|---|
| go2rtc | node-2/3 | 64–512 Mi | Sin estado (Secret) |
| Mosquitto | node-2/3 | 64 Mi | Sin estado |
| Frigate | node-1 (GPU) | 3–4 Gi + `/dev/shm` | Config y SQLite en `local-path` (con respaldo); grabaciones en NFS |
| Home Assistant | node-3 | 0,5–1 Gi | `local-path` con respaldo |

node-1 tiene ~6,3 Gi sin reservar: Frigate (request 3 Gi, límite 4 Gi, `PriorityClass` propia) cabe sin mover pods. Retención inicial: solo eventos 14 días; continuo 2 días.
Las cámaras graban dentro de la casa: nada público, cuentas propias en Frigate (puerto 8971) y HA.

## 7. Fases

| # | Entrega | Se da por hecha cuando |
|---|---|---|
| 0 | go2rtc en el cluster, RTSP con clave | 48 h de video sin cortes relevantes; sin clave no entra |
| 1 | Parlante ESP32 (ESPHome) | Un audio disparado desde el cluster se oye junto al baño |
| 2 | Mosquitto + Frigate, zonas, grabación; alerta si cae | Línea base de una semana; VRAM y latencia medidas |
| 3 | Home Assistant: regla, enfriamiento, Telegram | Cumple el criterio de activación de §4 |
| 4 | Evaluación con sonido | Informe de efectividad y decisión (seguir, barrera, otra) |
| 5 | Segunda cámara y nuevas alertas | VRAM y CPU con margen |

## 8. Pendiente de decidir (usuario)

- Un solo perro (Malinois); las barreras físicas no la detienen. ¿Dónde irá la cámara y el parlante?
- Sonido: voz grabada o tono.
- Home Assistant: instalación nueva (no hay una en el cluster).

## Fuentes (consultadas 2026-11-28)

go2rtc: <https://go2rtc.org/internal/xiaomi/>, <https://go2rtc.org/internal/streams/> ·
Frigate: <https://docs.frigate.video/configuration/object_detectors/>, <https://docs.frigate.video/frigate/hardware/>,
<https://docs.frigate.video/configuration/zones>, <https://docs.frigate.video/integrations/mqtt>,
<https://docs.frigate.video/configuration/custom_classification/object_classification>,
<https://github.com/blakeblackshear/frigate/blob/v0.18.3/docker/main/Dockerfile> ·
AVSAB 2021: <https://about.illinoisstate.edu/vfdouga/files/2021/08/AVSAB-Humane-Dog-Training-Position-Statement-2021.pdf>
