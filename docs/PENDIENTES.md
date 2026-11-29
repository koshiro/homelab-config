# Pendientes del homelab

Última revisión: 2026-11-21. Orden sugerido: **1 → 2 → 3**; el resto cuando el cluster esté estable.

**Avisos por Telegram:** el CronJob `avisar-pendientes` (namespace `monitoring`) lee este archivo desde `main` y avisa
de los `- [ ]` abiertos. Un pendiente con fecha lleva `⏰ AAAA-MM-DD HH:MM` (GMT-3, hora opcional; sin hora = 09:00):
avisa en la primera hora en punto desde su hora (el Job corre cada hora) y cada día a las 09:00 mientras siga abierto y vencido. Los lunes a las 09:00 llega el resumen de
todos los abiertos. Marcar `[x]` los silencia. Detalle en `cluster/03-monitoring/monitoring/avisar-pendientes.py`.

Arquitectura objetivo y plan por fases: [ARQUITECTURA.md](ARQUITECTURA.md). Este archivo detalla las tareas.

## 1. Pool `homelab-storage` (TrueNAS)

**Estado (2026-09-30):** VM 101 (`truenas-core`) **detenida y con `onboot: 0`**. El pool está importado **en solo lectura en el host Proxmox** (`/mnt/rescue/homelab-storage`). No arrancar la VM 101 mientras el pool esté importado en el host (doble import = corrupción): antes `zpool export homelab-storage`.

**Diagnóstico:**
- `homelab-storage` = **un solo disco** Seagate ST12000NT001 12 TB (`sdc`, serial ZRT0164N), log en WD 2 TB (`sdd`), cache en SSD WD 120 GB (`sdb`). Sin redundancia. 8.4 TB usados.
- SMART del 12 TB limpio. Los errores (`Unaligned write command` en lecturas, resets de `ata4`, enlace a 1.5 Gbps) vienen de **NCQ + cable/puerto**: con NCQ desactivado (`echo 1 > /sys/block/sdc/device/queue_depth`, no persiste tras reinicio) los errores bajan de ~120/minuto a esporádicos.
- Pool **DEGRADED** con errores permanentes desde el scrub de junio 2026: `media/Raws/2016/January/16/_KOR3587.NEF` y 3 objetos de `timemachine`. Durante el rescate fallaron además 2 previews de Immich (`thumbs/`, regenerables).
- Controladora Intel SATA en **modo RAID** (debería ser AHCI).
- WD 3 TB (`sde`) fuera de la VM; 1 sector reasignado, 6 errores CRC.
- ⚠️ El dataset `minecraft-server` estaba **vacío** y tapaba la carpeta homónima del dataset raíz donde vivían los datos reales: **los snapshots automáticos de Minecraft nunca respaldaron nada**. Lo mismo aplica a `immich-library` (carpeta en el dataset raíz, sin snapshots propios).

**Pasos:**
1. [x] Cambiar cable SATA + cable de poder del 12 TB (2026-10-01; ahora en SATA6G_3 = `ata3`).
2. [x] BIOS: controladora SATA en AHCI (2026-10-01). Revisado además: Restore AC Power Loss = Power On, ErP off, VT-x on, Aggressive LPM off. Microcode B4 de la BIOS → `intel-microcode` lo sube a 0xF8 al arrancar.
3. [x] Verificar enlace: `ata3` a 6.0 Gbps con NCQ y 0 errores tras el arranque (2026-10-01). Confirmar bajo carga con el scrub.
   - ⚠️ **2026-10-02 00:51 — import RW fallido.** VM 101 deshabilitada (discos del pool desasignados, `protection: 1`, config previa en `/root/vm101-config-antes-fase1.txt`). `zpool import -f -N homelab-storage` (lectura-escritura) provocó `VERIFY0(dmu_buf_hold_array(...)) failed (5) / PANIC at dmu.c:1342:dmu_write()` en `txg_sync` → `spa_flush_metaslabs` → `space_map_write`: EIO leyendo un *space map* (metadato de espacio libre dañado, probablemente por las escrituras con el enlace inestable). El primer txg no llegó a confirmarse, así que el estado en disco debería ser el previo. El import queda colgado con el lock global de ZFS: `zpool`/`zfs` (pvestatd, sanoid, syncoid, restic) se bloquean hasta reiniciar el host. `nvme` y los servicios siguen funcionando. **No reintentar import RW**; tras reiniciar solo `-o readonly=on`.
   - 2026-10-02 01:57: el reinicio se colgó esperando los procesos ZFS bloqueados; lo resolvió el watchdog de systemd. Import `-o readonly=on` OK: pool DEGRADED, errores permanentes solo en 1 RAW (`_KOR3587.NEF`) y 3 objetos de `timemachine`; cache (SSD retirado) UNAVAIL. Copia en curso de `homelab-storage/media` (1,72 TB: `Raws` 1,6 TB + `mami` 126 GB) → `respaldo/rescate/media` (unidad `rescate-media`, log `/root/rescate-media.log`, ~100 MB/s). **No hay otra copia de los RAW a mano**: no tocar el pool en RW hasta verificarla.
   - Diagnóstico `zdb -e -mm` (solo lectura, `/root/zdb-mm.txt`): los 816 metaslabs y sus space maps se leen sin errores (rc=0) → el EIO del import RW pudo ser transitorio; candidato a un reintento RW controlado tras verificar la copia.
   - El pool importado tiene `cachefile=default` (no se puede cambiar en solo lectura) y `/etc/zfs/zpool.cache` se vacía al arrancar; aun así, **exportar `homelab-storage` antes de reiniciar** para que nunca se importe RW en el arranque.
   - 2026-10-02 08:05: copia de `media` verificada (100 074/100 075 archivos; muestra de 300 sha256 idénticos; `_KOR3587.NEF` ilegible por completo, perdido). Congelada: `respaldo/rescate/media@verificado-20261002`, `readonly=on`.
   - 2026-10-02 08:10: **segundo intento RW (con `zfs_recover=1`) → mismo PANIC en `space_map_write`**. Falla determinista: el pool no admite escrituras. Solo usable en solo lectura. Queda colgado otra vez hasta reiniciar.
   - 2026-10-02 08:29: reinicio con drenado + apagado de invitados + SysRq `s`/`b` (evita esperar al watchdog con el import colgado; <1 min). `homelab-storage` no se importa al arrancar. Disco 12 TB: SMART PASSED, 0 reasignados/pendientes/irrecuperables, log de errores vacío → daño **lógico** (escrituras corruptas por el cable/puerto). **Autotest SMART largo en curso** (`smartctl -t long`, termina ~2026-10-03 04:08; ver con `smartctl -l selftest /dev/disk/by-id/ata-ST12000NT001-3LX101_ZRT0164N`). Decisión pendiente tras el test: (A) segundo disco 12 TB → copiar el pool en solo lectura a un pool nuevo y luego espejo; (B) recrear el pool en el mismo disco y que *arr vuelva a descargar; (C) mantener solo lectura. Además: copia externa de los RAW (hoy solo en `respaldo`, WD 3 TB con 1 sector reasignado).
   - Incidente menor: un `zfs unmount -a` desmontó por unos minutos `nvme/k8s/{immich,backups}`, la raíz del LXC `nas` y `respaldo/*`; remontados + `exportfs -ra`, sin archivos escritos debajo de los puntos de montaje. Nunca usar `-a` con varios pools.
   - Configuración persistente respaldada en `nvme/k8s/backups/arr-config/20261002/` (entra en sanoid/syncoid/restic): `sonarr`, `radarr`, `prowlarr`, `bazarr`, `overseerr`, `plex` (5,5 GB) desde los PVC `local-path` de k3s-node-1; `k8s-media-library/config` (qBittorrent y configs antiguas); `backups/` del pool; e `inventario-k8s-media-library.tsv` (8 219 archivos de `media/` y `downloads/` con tamaño y fecha). Si la media de *arr se pierde: restaurar configs, escalar las apps y lanzar «Search All Missing» en Sonarr/Radarr.
4. [x] ~~NCQ off persistente~~: no hace falta. Tras el cambio de cable el disco trabaja con NCQ (`queue_depth` 32) y el pool recreado está ONLINE sin errores (2026-10-10).
   - **2026-10-03 — opción B ejecutada.** SMART largo sin errores (disco sano, daño solo lógico). Antes de destruir: copiados y verificados por checksum a `respaldo/rescate/{comfyui,webodm-db}` la config y las 2 164 imágenes de ComfyUI (sin modelos: lista en `MODELOS-NO-COPIADOS.txt`) y la BD vieja de WebODM; RAW verificados en `respaldo/rescate/media` (100 074/100 075: **`Raws/2016/January/16/_KOR3587.NEF` ilegible en el pool, recuperarlo de la copia externa**). Descartados a pedido: Time Machine, biblioteca vieja de Plex, PhotoPrism, `backup_cleanup`, `cluster-config`, OpenClaw, proyectos de WebODM y la media de *arr (6,2 TB, se vuelve a descargar). Lista de lo descargado: `nvme/k8s/backups/arr-config/20261002/arr-descargado-20261003.json` y `series-descargadas-20261003.md` (77 series; se agregan a mano en Sonarr; las 316 películas siguen monitoreadas en Radarr).
   - Pool nuevo: `zpool create` sobre el disco entero (ashift 12, lz4, recordsize 1M, xattr sa, posixacl), sin cache (el WD 2 TB `sdd` perdió su etiqueta vieja de log con `zpool labelclear`). **Actualizado 2026-10-10:** SLOG en `sda4` (32 GB del SSD de arranque GIGABYTE) y `sdc`+`sdd` forman el pool desechable `scratch` (stripe, incompletos de qBittorrent). Los nombres `sdX` cambian entre arranques: hoy el 12 TB es `sdb`; usar `/dev/disk/by-id/`. Datasets `media` (RAW, restaurado con `zfs send` desde `@verificado-20261002`), `k8s-media-library` (config de qBittorrent, Prowlarr y Bazarr desde el tar + carpetas vacías) y `comfyui`. `zfs-import@homelab\x2dstorage.service` habilitado (corregido 2026-10-15: sin escapar el `-` no importaba). Exportado por NFS desde Proxmox (`proxmox/etc/k8s.exports`).
   - [x] PV/PVC de `media-library-pvc` (6 namespaces) y `comfyui-workspace-pvc` recreados contra 192.168.1.100; borrados los huérfanos `plex-media`, `bazarr-media`, `prowlarr-media` (2026-10-03). Suite *arr y Plex con `replicas: 1`. Marcador `.pool-recreado-20261003` en `media/{peliculas,series}`: con la raíz vacía Radarr/Sonarr no actualizan nada (failsafe «root folder is empty»). Radarr: 346 películas monitoreadas faltantes, «Search All Missing» lanzado. Sonarr: sin búsqueda (las series se agregan a mano desde la lista).
   - [x] ComfyUI de vuelta con sus modelos (`replicas: 1`, más SwarmUI y smartgallery; dataset `homelab-storage/comfyui` 86 GB).
   - 2026-10-03: **Overseerr → Seerr 3.5.0** (Overseerr archivado en 2026-02). Misma URL, namespace y PVC; migración automática de la BD (1 usuario, 472 solicitudes); Radarr, Sonarr y Plex probados OK. Respaldo previo: `nvme/k8s/backups/overseerr/overseerr-config-pre-seerr-20261003.tar.gz`. Suite *arr y Plex verificadas en su última versión.
   - qBittorrent nunca persistió su cola (`BT_backup` iba al contenedor: `XDG_CONFIG_HOME` sin `XDG_DATA_HOME`). Corregido en el repo (`XDG_DATA_HOME=/data/config/qbittorrent/data`); se aplica al levantar la suite.
5. [x] Scrub completo del pool recreado (2026-10-11): 8 h 30 min, 0 B reparados, 0 errores, pool ONLINE. Los 4 pools sanos (`zpool status -x`). Decidido: ZFS directo en Proxmox (hecho). Sigue abierto: segundo disco de 12 TB para espejo.
6. [x] ~~Rescatar el resto~~: resuelto con la opción B (2026-10-03): lo valioso se copió y restauró, el resto se descartó o se vuelve a descargar.
7. [x] ~~`qemu-guest-agent` en la VM 101~~: obsoleto; la VM 101 se destruyó el 2026-10-10 (ver § 4).

## 2. Rescate de minecraft, immich y pingvin ✅ (2026-09-30)

- Copiados con `rsync -aHAX` a datasets ZFS en Proxmox: `nvme/k8s/{minecraft,immich,pingvin}` (868 MB, 6.1 GB, 19.9 GB). Log: `/root/rescue-rsync.log` en Proxmox.
- Servidos por NFS desde Proxmox (`/etc/exports.d/k8s.exports`, solo `192.168.1.0/24`).
- Manifiestos apuntando a `192.168.1.100:/nvme/k8s/<app>`: `apps/minecraft/deployment.yml` (volumen inline), `apps/immich/01-storage.yaml`, `05-services/pingvin/pvc.yml` (StorageClass `nfs-proxmox`, PV estáticos `Retain`).
- Los manifiestos de pingvin estaban **vacíos** en el repo; reconstruidos desde el estado vivo del cluster.
- [x] Snapshots locales con **sanoid** en Proxmox (`/etc/sanoid/sanoid.conf`): horarios 24, diarios 14, semanales 4, mensuales 6 para `nvme/k8s/*` (2026-10-01).
- [x] Copia fuera del mirror NVMe: resuelto de otra forma. `syncoid-respaldo` replica `nvme/k8s` a `respaldo/k8s` cada noche y `restic-offsite` lo sube a R2.
- [x] Minecraft actualizado a 26.2 + plugins y datapacks al día + terreno sin cambios regenerado (detalle en `cluster/apps/minecraft/DATA-SAFETY.md`).
- [x] Minecraft → 26.3 (2026-11-16): Paper 26.3 b253 y Geyser 2.12.1 en el principal y el proxy; datapacks Vanilla Tweaks a 26.3; MinigamesWithFriends fijado por URL (1.2.3, sin build 26.3 en Modrinth). Snapshot `nvme/k8s/minecraft@pre-26.3`. Pendiente: probar clientes Java/Bedrock; spirals de Hielke también en 26.3 (zip del 2026-11-05, solo se reemplazaron los datapacks del PVC; snapshots `nvme/k8s/minecraft-spiral2|3@pre-26.3`); revisar en Modrinth si sale MinigamesWithFriends con 26.3 para volver a `MODRINTH_PROJECTS`.
- [x] Base de datos de Immich en CloudNative-PG (`local-path`). `homelab-postgres-2` (k3s-node-3) divergió tras el apagado del 2026-10-01 (`pg_rewind` fallaba); recreada el 2026-10-02 borrando PVC + pod → `homelab-postgres-5`. Cluster 3/3 (primario `-4`, réplicas `-1` y `-5` en streaming).

## 3. Limpieza del cluster ✅ (2026-10-01)

- [x] PVs huérfanos eliminados (12).
- [x] Recursos huérfanos eliminados (2026-10-01): Ingress `immich-manual-ingress` (el `immich-ingress` del repo pasó a entrypoint `web` sin TLS, igual que el resto), Service `immich-postgresql` (ExternalName), secret `immich-secrets`, `truenas-node-exporter` y servicios `truenas-exporter`/`truenas-node-exporter`, ns `traefik` vacío.
- [x] Montajes NFS a TrueNAS (`/mnt/homelab-storage`, `/mnt/pool_medios`, `/mnt/pool_downloads`) comentados en `/etc/fstab` de los 3 workers (respaldo `/etc/fstab.bak-truenas-20261001`).
- [x] Repo: manifiestos vacíos de Overseerr y namespaces/services/Ingress de la suite *arr y Plex reconstruidos desde el cluster (sin diff contra lo vivo).
- [x] Dataset `openclaw` en TrueNAS: desapareció al recrear el pool (2026-10-03).

## 4. Seguridad

- [x] Immich: credenciales de DB desde el secret `homelab-postgres-app` (`DB_USERNAME`/`DB_PASSWORD`), sin contraseña en el manifiesto (2026-10-01).
- [x] Secret `homelab-postgres-app` regenerado sin salto de línea (2026-10-01).
- [x] `/root/truenas-rescate/` (con `freenas-v1.db`, configuración y secretos cifrados de TrueNAS) borrado de Proxmox (2026-10-10). Los scripts que contenía están en el historial de git.
- [x] `qm destroy 101` (con sus zvols `nvme/vm-101-disk-*` ~57 GB, el `boot-pool` y el kubeconfig de admin que tenía en `/root/.kube`) y `qm destroy 9001` (`truenas-template`) el 2026-10-10. `zpool import` ya no muestra pools huérfanos.

- [x] Contraseña del vault rotada (2026-10-01): `ansible-vault rekey`, nueva contraseña fuera del repo en `~/.config/homelab/ansible-vault-pass` (guardarla también en el gestor de contraseñas), `.vault_password.txt` eliminado de git e ignorado. El historial solo contiene una versión antigua del vault con `vault_truenas_password` (TrueNAS se retira).
- [x] `.truenas-api-key` fuera del índice de git (2026-10-01); sigue en el historial. La VM 101 ya no existe, así que la key quedó inválida.
- [x] Contraseña del rol `immich` rotada (2026-10-01); `homelab-postgres-superuser` (secret de bootstrap de CNPG) alineado con la misma.
- [x] `WO_SECRET_KEY` de WebODM rotada (2026-10-01); `secret.sops.yml` ahora incluye `namespace: webodm`.
- [x] Cookies que se habían movido a `~/git/security-assessment/evidence/from-homelab-config/` (revisado 2026-11-29):
  la carpeta y los archivos ya no están en `~/git` ni en `~/Documents`, no aparecen en el historial de ese repo y su
  `.gitignore` local excluye `**/cookies*.json` (cambio aún sin commitear allí).
- [x] ~~TrueNAS por tailnet~~: obsoleto, TrueNAS retirado (el pool vive en Proxmox).
- [x] **qBittorrent:** WebUI de vuelta en `qbittorrent.danielriquelme.cl` tras Cloudflare Access (2026-10-10, PR #31); NodePort 30808 queda para LAN/tailnet. `networkpolicy.yml` no está aplicado (solo `allow-arr-suite-communication`). Sin login desde la red de pods (`WebUI\AuthSubnetWhitelist=10.42.0.0/16`, lo fija el init container del Deployment; 2026-10-10, PR #40): Access es la única barrera pública. La contraseña sigue para clientes fuera de esa red.
- [x] Cloudflare Access para apps de administración: la app «Homelab admin» cubre grafana, comfyui, swarmui, galeria, chat, sonarr, radarr, prowlarr, bazarr y qbittorrent (verificado por API 2026-10-10). Recordatorio: el comodín `*.danielriquelme.cl → traefik` hace público todo Ingress; agregar a Access cada app de administración nueva.

## 4b. Postgres — respaldo PITR ✅ (2026-10-15)

- **Garage v2.4.1** (S3 local; MinIO Community está archivado desde 2026) en pve: `proxmox/etc/garage.toml`,
  `proxmox/systemd/garage.service`, datos en `nvme/k8s/garage` (quota 50G; entra en sanoid, syncoid a `respaldo` y
  restic a R2). API S3 en `192.168.1.100:3900`, bucket `cnpg-backups`, llave `cnpg` (secretos en `/etc/garage/`).
- **cert-manager v1.21.2** y **plugin Barman Cloud v0.15.1** (`cluster/00-infrastructure/`).
- `cluster/apps/postgresql/`: ObjectStore `garage` (retención 30 días, gzip), `plugins:` en el Cluster (WAL continuo;
  aplicarlo reinicia las 3 instancias por turno) y ScheduledBackup diario 06:20 UTC (03:20 Chile). Secreto
  `02-garage-secret.sops.yaml`. El manifiesto del Cluster se limpió del `status` volcado bajo `spec`.
- Verificado: WAL archivado en ~0,5 s; respaldo base de 76 MiB en 23 s; **restauración de prueba** (cluster
  `pitr-prueba` desde Garage) idéntica a producción (170 MB, 3 290 assets). `check-backups.sh` vigila el WAL (≤ 6 h) y
  los snapshots/réplica de `garage`.
- Se mantiene el `pg_dump` diario de immich como segunda vía (formato lógico, restaurable en otra versión).
- [x] CNPG 1.27.0 atrasado: el operador corre 1.30.1 (chart 0.29.1, verificado 2026-11-29).

## 4b2. Mantención urgente de Proxmox (bug de ZFS)

2026-10-01 09:07: el primer respaldo restic disparó `VERIFY(avl_find(...) == NULL) failed / PANIC at avl.c:625:avl_add()` en `zfsctl_snapshot_mount` (automount de `.zfs/snapshot`, bug de OpenZFS 2.3.3). Los datos están intactos (pools sanos), pero quedan hilos del kernel colgados en estado D y el montaje/desmontaje de snapshots bloqueado hasta reiniciar.
- [x] `restic-offsite.sh` ya no usa `.zfs/snapshot`: monta el snapshot explícitamente en solo lectura.
- [x] Mantención 2026-10-01: Proxmox 9.0.3 → **9.2.21**, ZFS **2.4.4**, kernel **7.0.14** (6.14.11 queda como respaldo en el menú de arranque). El apagado ordenado funcionó; el reinicio se colgó desmontando los snapshots bloqueados y requirió reset por KVM. Tras arrancar, `respaldo` no se importó (`zpool.cache` vacío): se registraron `nvme` y `respaldo` en el cache. No se ejecutó `zpool upgrade`.
- [x] Snapshots colgados borrados y primer respaldo restic lanzado con el script nuevo (sin PANIC).

## 4b3. Swap del host con RAM libre (bug ZFS 2.4 + kernel 7.0)

Desde el kernel 7.0, `vmalloc` intenta primero un bloque de orden alto y, si falla, despierta a `kswapd`. ZFS 2.4 lo
hace al crecer sus caches de bloques de 1M (`recordsize=1M` en todo `homelab-storage`): kswapd recupera memoria con
15–20 GB libres, encoge el ARC (baja a ~2,4 GB) y manda a swap RAM fría de las VMs. Confirmado 2026-10-10 con un
histograma sobre `vmscan:mm_vmscan_wakeup_kswapd`: 49/49 despertares en 4 min eran orden 10 desde
`spl_cache_grow_work → __vmalloc`. El swap del host crecía ~4–5 GB al día, en ráfagas (respaldos, reinicios de pods).
Mismo cuadro que [openzfs#18893](https://github.com/openzfs/zfs/issues/18893) (PVE 9.2, kernel 7.0.14, ZFS 2.4.4, 62 GB).

- [x] 2026-10-10: swap vaciado (`swapoff -a && swapon -a`) y `systemctl set-property qemu.slice MemorySwapMax=0`
  (versionado en `proxmox/systemd/drop-ins/qemu-slice-sin-swap.conf`). Mitiga el swap, no la causa: kswapd sigue
  despertando y el ARC sigue oscilando.
- [x] Comprobado 2026-10-14: `memory.swap.current` de 102/103/104 en 0. El swap del host (1,1 GB de 8 GB) es todo de
  `system.slice` (demonios Perl de PVE fríos: pveproxy, pvedaemon, pve-ha-*), sin swap-out activo. ARC en ~2,2 GB
  de 6 GB: sigue encogido, como se esperaba hasta el arreglo definitivo.
- [x] Alerta `SwapOutHostProxmox` (2026-10-14): swap-out del host > 256 MiB/h durante 15 min, además de
  `SwapHostProxmox` al 50 %. Con 100 MiB/h sonaría casi a diario: la línea base es 0–60 MiB/h con ráfagas de
  0,4–1,7 GB/h (13-10 08:00 y 14-10 desde las 19:00) que vuelven a entrar, por eso el uso total se queda en ~1 GB.
- Estado 2026-10-14: PR #19276 sigue en borrador; el host tiene `proxmox-kernel-7.0.14-20` y está disponible el
  7.0.14-23 (sin el fix).
- [ ] **Arreglo definitivo** (elegir uno y programarlo en una ventana de mantención):
  - ZFS con el fix: seguir [PR #19276](https://github.com/openzfs/zfs/pull/19276) (borrador al 2026-10-10; quita
    `__GFP_KSWAPD_RECLAIM` del intento de orden alto en `kv_alloc`). Cuando llegue a un `zfs` 2.4.x de Proxmox o a
    `proxmox-kernel-7.0`, actualizar, reiniciar el host y retirar el drop-in de `qemu.slice`. Revisar los changelogs
    con `apt-get changelog proxmox-kernel-7.0.<x>-pve-signed` (el 7.0.14-23 no lo trae).
  - Kernel donde `vmalloc` no despierte kswapd: los reportes dicen que empezó al pasar de 6.17 a 7.0. Un kernel
    6.17 de Proxmox con ZFS ≥ 2.4 serviría. **No sirve el 6.14.11 instalado**: trae ZFS 2.3.4 y `homelab-storage`
    tiene activa `block_cloning_endian` (feature de 2.4), así que importaría en solo lectura.
  - **Aplicado 2026-10-15 14:34 (reinicio de pve):** `spl_kmem_cache_obj_per_slab=1` en `proxmox/etc/zfs.conf`
    (copiado a `/etc/modprobe.d/`, dentro del initramfs) y kernel **7.0.14-24** (tampoco trae el fix). Tras arrancar
    `spl_kmem_cache_obj_per_slab` = 1.
    - [x] Repetir el histograma de `mm_vmscan_wakeup_kswapd` y mirar `SwapOutHostProxmox` y el ARC unos días
      (~2026-10-18). Plan original: probar
    `spl_kmem_cache_obj_per_slab=1` en
    `proxmox/etc/zfs.conf` (baja esas peticiones de orden 10 a orden ≤8) y, si el ARC sigue desplomándose,
    `zfs_arc_shrinker_limit` (hoy 0; el issue sugiere ~1300 para 64 GB).
- Diagnóstico 2026-11-04: `spl_kmem_cache_obj_per_slab=1` no bastó. Con 15 GB libres kswapd sigue despertando
  (histograma de 90 s: `spl_kmem_cache`, orden 8 `GFP_ATOMIC` y orden 0), el swap-out base es de 20–150 MiB/10 min
  y hubo un pico de ~10 GB el 3-nov 02:05–03:30 (GMT-3). El ARC sigue en ~2,1–2,5 GB de 6. Todo el swap es de
  `system.slice` (pveproxy/pvedaemon fríos); el caché de página es de 344 MB, así que kswapd solo puede sacar RAM
  anónima y `vm.swappiness` no cambia nada. El fix **#19276 se fusionó en OpenZFS el 2026-10-19**, pero
  `proxmox-kernel-7.0` 7.0.14-25…28 (ZFS 2.4.4-pve1) no lo trae.
  - [x] Aplicado 2026-11-04 en el host (`proxmox/systemd/drop-ins/system-slice-sin-swap.conf`):
    `systemctl set-property system.slice MemorySwapMax=0 && swapoff -a && swapon -a`; swap usado 1,1 GB → 0.
    Mitiga el aviso, no la causa. Retirar junto con el de `qemu.slice` cuando llegue un kernel de Proxmox con el fix
    (mirar `apt-get changelog proxmox-kernel-7.0` buscando «kswapd» o «vmem»; hoy está disponible el 7.0.14-28).
- 2026-11-11: `SwapOutHostProxmox` otra vez (361 MiB/h a las 08:46, 300–500 MiB/h desde las 09:00) con 15,8 GB
  libres, ARC en 2,0 GB de 6 y swap usado total de 49 MB: es la misma RAM fría que sale y vuelve a entrar. Con
  `qemu.slice` y `system.slice` en `MemorySwapMax=0` (eventos `max`/`fail` en 0), solo pueden ir a swap `init.scope`
  (systemd, 2,4 MB) y `user.slice`. Kernel instalado 7.0.14-24; disponible 7.0.14-28, sin el fix.
  - [x] Cerrar el hueco con `proxmox/systemd/drop-ins/init-scope-sin-swap.conf` y `user-slice-sin-swap.conf`:
    `systemctl set-property init.scope MemorySwapMax=0 && systemctl set-property user.slice MemorySwapMax=0 &&
    swapoff -a && swapon -a`. Con eso no queda nada que kswapd pueda mandar a swap; `SwapHostProxmox` deja de ser
    señal de nada hasta que se retiren los cuatro drop-ins con el kernel arreglado.
  - 2026-11-21: aplicado (estaban versionados desde el 11-11 pero no en el host). Los cuatro en `MemorySwapMax=0`, swap
    usado 0. `init.scope` es transitoria: `set-property` la guarda en `/run` y systemd no lee drop-ins de `/etc` para
    ella, así que la reaplica en cada arranque `proxmox/systemd/init-scope-sin-swap.service` (habilitado).
- Revisión 2026-11-21: `SwapOutHostProxmox` no sonó en 6 días; el **ARC volvió a 6,1 GB de 6,4** (estuvo en ~2 GB
  desde octubre) con 12 GB libres. kswapd sigue despertando (90 s: 270 de orden 0, 14 de orden 8), ya sin efecto
  visible. Kernel instalado 7.0.14-24; disponible 7.0.14-30, cuyo changelog (‑29 y ‑30) tampoco trae el fix #19276.
- No ejecutar `zpool upgrade` mientras tanto: cada feature nueva cierra la vuelta a versiones anteriores de ZFS.
- Descartado: el balloon con free-page-reporting y THP no son la causa (en el foro de Proxmox VMs con `balloon: 0`
  también caían a swap); `vm.swappiness` no influye; `vm.watermark_boost_factor=0` solo calla kswapd unos minutos.

## 4c. VMs k3s-node-2/3 con CPU kvm64

VM 103 y 104 no tenían `cpu:` en Proxmox → QEMU usa `kvm64` (sin x86-64-v2: NumPy reciente, Immich ML v3, PyTorch
fallan). Immich ML está fijado a k3s-node-1 (`cpu: host`) por eso.
- [x] 2026-10-08: `cpu: host` puesto en 103 y 104 **como cambio pendiente** (sin reiniciar; ver `proxmox/README.md` § VMs del cluster k3s).
- [x] 2026-10-10: stop/start de 103 y 104 hecho (drain + `qm shutdown`/`qm start`); `sse4_2` y `avx2` presentes, `qm pending` limpio.
- [x] 2026-10-10: Immich ML sin `nodeSelector`; server y ML prefieren k3s-node-3 (con Redis) y excluyen pibot. Tabla de nodos de `docs/DISENO-APPS.md` actualizada.

## 4d. Sitios estáticos independientes de Proxmox

- [x] josekast.cl y noledigasanadie corren en pibot con contenido en su disco (`/var/lib/homelab-<sitio>`), NodePort 30890/30891 y respaldo diario al NAS (2026-10-06).
- [x] **Túnel `pibot-webs`** (id `e09353d9-9758-46ad-9305-1b924e3e4a45`, creado por API 2026-10-06): conector `cloudflared-webs` en pibot, `josekast.cl`/`www` → `:30890`, `noledigasanadie.danielriquelme.cl` → `:30891` (CNAME propio, gana al comodín). Verificado: los 3 hostnames responden 200 y las peticiones pasan por los conectores de pibot. Las reglas `josekast.cl` del túnel `pve` y los Ingress quedan como vuelta atrás (devolver el CNAME al túnel `pve`).

## 4f. Pool `nvme` sin espejo: reemplazar `nvme1n1` (2026-10-17)

`nvme1n1` (KingSpec NE-512 2280, INNOGRIT IG5216 sin DRAM) frenaba todo el pool: 113–389 ms por escritura en ráfagas
de 4–7 min contra 1–3 ms de `nvme0n1`. Se sacó del espejo el 2026-10-17 09:06. La prueba del mismo día
(`scripts/ssd/prueba.sh`) mostró que **la causa es la caché SLC con una NAND muy lenta debajo, más la falta de TRIM**;
no la temperatura, APST ni la ranura (detalle, cifras y cómo volver a espejo en `proxmox/README.md` § Discos y pools). Hasta reemplazarlo, los discos de las VMs y `nvme/k8s/*` dependen de la
réplica nocturna a `respaldo` y de restic a R2: una falla de `nvme0n1` pierde hasta un día de datos y deja el cluster
sin workers.
- [x] ~~**Comprar el reemplazo.**~~ Decidido 2026-11-21: **no se compra otro NVMe para pve**; `nvme1n1` sigue como
  disco de respaldo (pool `replica`, réplica horaria) y `nvme/` queda sin espejo. Lo que sigue es la ficha que se
  había pensado: M.2 **2280** (es la ranura que queda libre), NVMe ≥512 GB, **con DRAM** y TLC (p. ej.
  Samsung 970 EVO Plus, WD Red SN700, Kingston KC3000). La cifra que importa es la **escritura sostenida tras la caché**
  (buscarla en reseñas, no en la ficha): ≥500 MB/s; el NE-512 da ~75 MB/s y su ficha dice 1700–1800. La ranura negocia
  PCIe Gen3 x4, así que un Gen4 no rinde más. Al instalarlo, correr `scripts/ssd/prueba.sh` antes del `zpool attach`.
- [x] **TRIM del pool `nvme`** (2026-10-17 10:55): `zpool set autotrim=on nvme` y un `zpool trim nvme` para lo
  acumulado desde el TRIM mensual de Debian del 4-oct. Motivo: sin TRIM, el NE-512 escribía 128K a 29 MB/s con p99 de
  169 ms; tras TRIM, a 1250 MB/s con p99 de 0,8 ms, y `nvme0n1` también es sin DRAM. El TRIM manual tardó 5 min
  (10:55–11:00) con `nvme0n1` al 97 % de uso, pero escribiendo en 1 ms y con los workers en ≤5 % de iowait. El cron mensual de Debian sigue como red de seguridad.
- [x] Revisión del 2026-10-18 (24 h desde el 17-oct 11:48): `pve/nvme0n1` con escritura máxima de 1 ms y los discos de
  los workers con ≤16 ms (antes, 0,6–7,4 s). Sin ráfagas de iowait salvo la de node-1 descrita abajo, que no es del NVMe.
- [x] Repetir `hl.py io --ventana 24h` el 2026-10-25 con los mismos umbrales (`pve/nvme0n1` ≤5 ms, workers <50 ms).
  Hecho 2026-11-21 (24 h y 7 d): `pve/nvme0n1` 5 ms, workers ≤31 ms (node-1), `pve/nvme1n1` 0 ms con ~41 MB/s de
  réplica. Cumple.
- [ ] **Pico nocturno de node-1** (2026-10-18 04:40–05:20): 30 % de iowait con su disco en 7 ms. Lo causaron ~200 MB/s
  de lectura NFS desde `sdb` (HDD de `homelab-storage`, al 98 % de uso), justo después de una importación (escritura de
  ~20 GB a las 04:30) y del aviso de Plex «Library section … (Programas de TV) will be updated». Plex no registró
  detalle, pero sus tareas nocturnas fallaban con `Error creating directory "transcoding": Permission denied` (23 veces
  en ese tramo; también en `VoiceActivityDetectionManager`). Revisar los permisos del directorio de transcodificación
  de Plex y si ese fallo repite la lectura de archivos completos.
  - [x] 2026-10-18 18:52: causa del error. `TranscoderTempDirectory` valía `transcoding` (ruta relativa); el proceso
    corre en `/run/s6-rc…/svc-plex` (de root), así que no podía crear la carpeta. La reproducción caía a
    `TMPDIR=/run/plex-temp` y funcionaba; la detección de voz y otras tareas de fondo fallaban (1 069 errores en el
    log del día). Preferencia vaciada por la API → Plex usa `/config/…/Cache/Transcode` (excluido del respaldo).
    `media.py transcode`: HEVC 4K → H.264 720p con nvdec/nvenc y pipeline completo en GPU a ~9×, sin errores nuevos.
  - [x] 2026-10-19: `hl.py io --en 2026-10-19T08:00:00Z --ventana 1h` y el log de Plex: ¿volvió el pico sin el fallo?
    Revisado 2026-11-21: esa noche volvió (node-1 31 % de iowait con su disco en 4 ms; `pve/sdb` al 99 %), pero las
    noches del 20 y 21 de noviembre en la misma hora quedan en 2 % y los logs actuales de Plex no tienen ningún
    `Permission denied`. Cerrado: era lectura NFS del HDD, no el disco del worker.
- [x] ~~Instalarlo con apagado ordenado~~ (no se compra; ver arriba). Era: `playbook_graceful_shutdown_cluster.yml`, `zpool attach` sobre
  `nvme-NXM-512_2242_0007134003512`, esperar el resilver y `zpool scrub nvme`. Comparar la latencia de escritura de
  los dos discos en una ráfaga (consulta `node_disk_write_time_seconds_total / node_disk_writes_completed_total`).
- [x] ~~Más adelante~~ (descartado con la compra): `nvme0n1` también es sin DRAM (MAXIO MAP1202) y registra 2398 transiciones de estrangulamiento
  térmico. Si el disco nuevo rinde mucho mejor, cambiar este también por uno igual.
- [x] **Decidido (2026-10-18): pool `replica`**, réplica horaria por syncoid de `nvme/k8s`, los discos de las VMs
  102–104 y el LXC 110 (`proxmox/README.md` § Discos y pools). Volver al espejo se descartó: tras la caché SLC
  cada escritura del pool esperaría a los 75 MB/s del NE-512, y un resilver (133 GB) ya la supera. Contexto:
  Probado el 2026-10-17: SMART sano (13 % de desgaste, 0 errores de medio),
  lectura buena (4300 IOPS 4K QD1, 0,2 ms) y ~120 GB de caché SLC a 1260 MB/s tras un TRIM; después cae a ~75 MB/s
  sostenidos (rendimiento típico de QLC aunque la ficha dice TLC). Quedó vacío y con TRIM completo. No sirve para
  discos de VMs, SLOG ni L2ARC. Opciones, de más a menos útil:
  1. **Copia fría fuera de línea**: en un gabinete USB, una tercera copia de `respaldo/k8s` que se conecta una vez al
     mes (protege contra un borrado o un ransomware que alcance a `respaldo` y a R2). Escribe a ráfagas y descansa
     entre copias, que es justo lo que este disco hace bien mientras la copia incremental quepa en la caché.
  2. **Reemplazar a `sdd` en `scratch`** (WD 2 TB con sectores pendientes, § 5): descargas incompletas de qBittorrent
     con `sync=disabled` y `autotrim=on`. Ojo: node-1 llega a bajar a ~95 MB/s, más que los 75 MB/s sostenidos; sirve
     si las descargas grandes caben en la caché. Baja `scratch` de 2,6 TB a ~1,4 TB.
  3. Disco de uso general en un PC (biblioteca de juegos, lectura): ahí la escritura sostenida casi no importa.

## 4g. etcd de pibot: el NVMe se atasca y tumba el API (2026-11-11)

El NVMe de pibot (Toshiba KBG30ZMV256G, BG3 sin DRAM, PCIe 2.0 x1) hace fsync en ~2,5 ms de media (99 % bajo 8 ms,
`dd oflag=dsync` 4K = 7,9 ms) pero se atasca a ratos: escrituras de 0,5–2,5 s con 1 MB/s durante 30–60 s. En 30 días
pasó 3 veces (`node_disk_write_time` > 200 ms/op): 10-29 02:50, 11-09 (incidente de minecraft en pibot) y 11-11 02:47;
las dos «limpias» caen en la ventana de respaldos 02:40–02:50, aunque los cuatro jobs de pibot mueven < 40 MB.
Efecto en cadena el 11-11 02:47: etcd `slow fdatasync` → API con `Handler timeout` → el cloud-controller-manager de
k3s no renueva su lease en 10 s → `leaderelection lost` → **k3s sale** (exit 1, reinicio 42 de la unidad) → API
caído 02:47:41–02:49 (+ ~1 min de 503) → los 4 controladores de Flux pierden su lease (30 s), salen con 1 y
encadenan CrashLoopBackOff (`failed to get server groups: 503`) → aviso `PodReiniciando` 02:50–03:20. El 11-10 18:50
y el 10-29 02:50 Flux reinició igual sin que k3s cayera (bastó el atasco).

- [x] 2026-11-11 (PR de esta sección): sin elección de líder en k3s (`pibot/etc/k3s-config.yaml`:
  kube-controller-manager, kube-scheduler y cloud-controller-manager con `leader-elect=false`; un solo server) y en
  Flux (`--enable-leader-election=false`, 1 réplica y `Recreate`). Un atasco ahora solo retrasa; no mata procesos.
  Métricas de etcd expuestas (`etcd-expose-metrics`, job `etcd`) y alertas `EtcdFsyncLento` (p99 > 100 ms 5 min) y
  `K3sServerReiniciado`. Aplicar en pibot: copiar el config y `sudo systemctl restart k3s` (API ~2 min caído).
- [ ] Si `EtcdFsyncLento` suena fuera de la ventana de respaldos o más de una vez por semana: cambiar el NVMe de
  pibot por uno con DRAM (o mover etcd a un disco aparte). Diagnóstico: `hl.py io --en <hora>`; `curl -s
  http://192.168.1.15:2381/metrics | grep etcd_disk_wal_fsync_duration_seconds_bucket` da el histograma acumulado.
- [x] 2026-11-15: la alerta saltó 11-14 y 11-15 a las 02:53 (GMT-3), p99 ~425 ms, con `pibot/nvme0n1` al 87 % de uso y
  190 ms por escritura (iowait 68 %): coincide con diez `config-backup-*` de pibot a la vez (02:45–02:48; cada uno
  hace `apk add` + rsync sobre el mismo NVMe). Escalonados a uno cada 3 min entre 02:30 y 02:57 (PRs de esta fecha).
  Aparte hubo picos menores fuera de la ventana (11-14 20:56 ~360 ms 4 min, sin llegar a disparar; 21:01 ~110 ms):
  si tras el escalonado `EtcdFsyncLento` vuelve a sonar de madrugada o fuera de respaldos, ejecutar el punto anterior
  (el NVMe tiene 37 % de desgaste y 104 881 entradas en su log de errores; `smartctl -a /dev/nvme0n1`).
- 2026-11-21: **se cumple la condición.** `EtcdFsyncLento` sonó 6 veces desde el 15, y el 21 fuera de la ventana de
  respaldos (p99 255 ms a las 13:15, 128 ms a las 15:45 y 169 ms a las 17:25 GMT-3) con la latencia media de
  escritura del disco bajo 25 ms: son atascos cortos del propio NVMe. Falta decidir el cambio (punto de arriba).
- 2026-11-18 ~21:29 → 2026-11-20 ~13:09 (GMT-3): **pibot estuvo caído ~40 h** sin apagado registrado (`last` sin
  `shutdown`; el reloj volvió con fake-hwclock al 18-nov 21:17). **Causa: corte eléctrico en la oficina donde está
  pibot** (confirmado por Daniel 2026-11-21), no una falla de la Pi. `throttled=0x0` al volver. Sonaron `NodoCaido`, `TargetCaido` (kubelet de los 4 nodos, que se raspa por el API) y
  `K3sServerReiniciado`.
  - [ ] Opcional (sin urgencia; esta caída ya tiene causa): hacer persistente el journal de pibot
    (`Storage=persistent`, con tope bajo, p. ej. `SystemMaxUse=200M`) para diagnosticar una caída futura.

## 4h. Desgaste del NVMe de pibot (2026-11-15 21:19 GMT-3)

Diagnóstico del 2026-11-15: Toshiba KBG30 256 GB al **37 % de vida usada**, 17,7 TB escritos en 15 458 h, 1 431 apagados
inesperados; hoy recibe ~20 GB/día (VictoriaMetrics, media de 7 días). `k3s-server` (etcd embebido) escribe ~8 GB/día
(~45 %): el WAL son solo 1,3 GB, pero hay 2,8 commits/s al backend (bbolt reescribe páginas de 4 KB en cada uno). Su
origen son los `PUT leases`: **3,6/s ≈ 313 mil/día**, y seis leases hacen 3,0/s (operador CNPG, plugin barman-cloud,
`homelab-postgres`, `investigacion-pg`, `k3s` y `k3s-etcd`, 0,5/s cada uno). Descartados: Flux (34 reconciles/10 min),
journald (en RAM), logs de pods, meshmonitor (SQLite de 173 MB, 0,5–3 GB/día) y el journal de ext4.

- [x] 2026-11-15 21:20 GMT-3: PR #205 (mergeado): sin elección de líder en el operador CNPG y en el plugin barman-cloud
  (−1,0/s) y `primaryLease` 60/40/10 s en `homelab-postgres` e `investigacion-pg` (−0,8/s). Costo: tras una muerte sucia
  del primario de `homelab-postgres` la promoción espera hasta 60 s. `k3s` y `k3s-etcd` no son configurables.
  **Verificado 21:50: el operador y el plugin ya no renuevan (−1,0/s, quedan ~2,6/s), pero el `primaryLease` NO se
  aplicó en caliente**: el instance manager fija los tiempos en su primer `Acquire`, así que los dos primarios siguen
  renovando cada 2 s hasta que su pod reinicie.
- [x] 2026-11-15 21:31–21:41 GMT-3: `primaryLease` aplicado reiniciando los primarios (anotación
  `kubectl.kubernetes.io/restartedAt` con `--field-manager=reinicio-manual`; no hay plugin `kubectl cnpg`).
  `investigacion-pg`: ~5 min de reinicio (Postgres tardó en apagarse). `homelab-postgres`: rolling de las réplicas y
  switchover `-1` → `-4` en ~1,5 min; sano 3/3. Los dos leases quedaron con `leaseDurationSeconds: 60`.
- [x] 2026-11-15 21:43 GMT-3: verificado el efecto del PR #205. `PUT leases`: **1,83/s** (era 3,62/s, −49 %), que
  coincide con lo que queda: `k3s` y `k3s-etcd` 0,5/s cada uno, 4 node leases 0,4/s, apiserver 0,1/s, cert-manager
  0,14/s y los dos Postgres 0,1/s cada uno. Flux aplicó las 4 Kustomizations; operador y plugin `Running` con
  `--leader-elect=false`. Más no se puede bajar sin tocar k3s.
- [x] ⏰ 2026-11-16 21:00 Leer la medición de 24 h: `~/iosample.sh` (PID 455970) corre en pibot desde 2026-11-15 20:54 y
  anota las escrituras por proceso y por cgroup cada 30 s en `~/iosample.log` (unos 3 MB/día). Resumen: `ssh
  daniel@k3s-node-0 'awk -F"|" "{s[\$2\"|\"\$3\"|\"\$4]+=\$5} END{for(k in s) printf \"%.0f MB %s\n\", s[k]/1e6,
  k}" iosample.log | sort -rn | head -15'`. Objetivo: atribuir los ~12 GB/día que no son etcd (el muestreo de 60 s
  solo explicó ~7 GB/día de 20). Después detenerlo: `ssh daniel@k3s-node-0 'sudo kill 455970'`.
  - Leído 2026-11-21. El script murió con la caída de pibot del 18; midió 3 días (15-nov 20:54 → 18-nov 21:29):
    `k3s.service` **6,4 GB/día**, **meshmonitor 5,5 GB/día** (su SQLite de 165 MB con WAL de 70 MB; mucho más que el
    0,5–3 estimado), `systemd` 1,6 GB/día, jbd2 0,5, containerd 0,3, sqlite3 del respaldo de una web 0,2. El
    `~/iosample.log` (5,8 MB) queda en pibot.
- [x] Con esa medición, decidir qué escritura sale de pibot. Candidatos: meshmonitor (SQLite; **no a NFS**: el WAL y los
  bloqueos corrompen la base sobre NFS) → PostgreSQL si su versión lo soporta, recortar la retención de telemetría o
  moverlo a un worker. Para datos desechables, el destino del NAS es el pool `scratch` (2 HDD sin redundancia,
  `sync=disabled` en `scratch/qbittorrent`), no `homelab-storage`. Ojo: mover escrituras a un worker solo traslada el
  desgaste al NVMe sin espejo de pve, que ya recibe ~111 GB/día.
  - 2026-11-21 (PR #218): **meshmonitor a k3s-node-3**. Había caído en pibot por accidente (sin afinidad). Ahora
    tiene afinidad requerida fuera del control-plane y PVC nuevo `meshmonitor-data-worker`, copiado con la app
    detenida (sha256 idéntico, `integrity_check` ok). En pve suma ~5 % a lo que ya recibe. El bot y el admin
    siguen en pibot (no escriben).
  - [x] ⏰ 2026-11-28 Borrar el PVC viejo `meshmonitor-data` (hecho 2026-11-29 09:05 GMT-3). Antes se verificó el
    respaldo del PVC nuevo (`/nvme/k8s/backups/apps/meshmonitor`, 2026-11-29 02:48, `integrity_check` ok).
- [ ] Si tras el PR #205 y el escalonado de respaldos el desgaste sigue alto: mover el datastore de k3s a Postgres en pve
  (`--datastore-endpoint`) o etcd a otro disco; es el único cambio que lo resuelve de raíz (cambio grande).

## 5. Monitoreo — VictoriaMetrics + Grafana

Decisión 2026-10-08: **VictoriaMetrics single-node** en vez de kube-prometheus-stack. Usa PromQL y los mismos exporters y dashboards, pero ocupa ~5–10× menos RAM y disco (~0,5 GB en total contra 1,5–2,5 GB), no necesita operador, CRDs ni Helm. Desde 2026-10-16 lo aplica Flux (Kustomization `monitoring`, sin HelmRelease).

**Componentes** (`cluster/03-monitoring/monitoring/`, ns `monitoring`):
- `victoria-metrics`: base de métricas y scraper a la vez (`scrape.yml`), retención 90 días, datos en el dataset ZFS `nvme/k8s/victoria-metrics` (quota 30G, NFS; sin syncoid ni restic, 2 snapshots diarios). Prefiere node-2; nunca pibot.
- `node-exporter` (DaemonSet en los 4 nodos, cada 15 s), `kube-state-metrics`, cAdvisor y kubelet (volúmenes); `pve-exporter` (API de Proxmox) y `speedtest-exporter` (1 por hora).
- `grafana` 13 con base SQLite en `local-path` (respaldo `config-backup-grafana`), datasource y dashboards provisionados desde `dashboards/` (Node Exporter Full, Kubernetes Views, Proxmox, Speedtest, VictoriaMetrics). `grafana.danielriquelme.cl` tras Cloudflare Access.
- `vmalert` (reglas en `alert-rules.yml`, cada 30 s) → `alertmanager` → Telegram (mismo bot que `notify-telegram`). Críticas se repiten cada 2 h, el resto cada 12 h.
- Host Proxmox: `prometheus-node-exporter` (Debian, :9100, job `pve-host`) + `textfile-metrics.sh` cada 5 min (pools ZFS, datasets, SMART con `-n standby`).
- Login: JWT de Cloudflare Access (`Cf-Access-Jwt-Assertion`, app «Homelab admin»): entras con tu correo, sin contraseña. `admin` del secret queda de emergencia vía port-forward.
- Secretos: `secret-grafana.sops.yaml`, `secret-proxmox.sops.yaml`, `secret-alertmanager-telegram.sops.yaml` (entran por `solo-flux/`; los descifra Flux).

**Hecho (2026-10-08):**
- [x] Manifiestos y dashboards en el repo; capa `03-monitoring` activa en `cluster/kustomization.yml`. Eliminados HelmRelease/HelmRepository de kube-prometheus-stack y los `ServiceMonitor`.
- [x] `pve-exporter` arreglado: nunca autenticó (no expande `${PVE_*}` en `pve.yml`, y el token del secret vivo daba 401). Ahora usa `PVE_TOKEN_NAME`/`PVE_TOKEN_VALUE` y el token versionado (válido). Imagen fijada en 3.10.1.
- [x] Speedtest de cada 2 min a 1 por hora (cada prueba satura el enlace).
- [x] Host Proxmox: dataset `nvme/k8s/victoria-metrics` (quota 30G), `k8s.exports`, `sanoid.conf`, `syncoid-respaldo.service` y `check-backups.sh` copiados. ACL del token: `pveum acl modify / --tokens 'monitoring@pve!monitoring-token' --roles PVEAuditor` (tiene `privsep=1`; el rol solo estaba en el usuario → 403 `Sys.Audit`).
- [x] Borrado el Grafana manual (ns `grafana`) y el secret huérfano `monitoring/truenas-api-credentials`.
- [x] Verificado: todos los targets `up` (speedtest al primer scrape de la hora), ~17 k series, stack completo ~510 MiB de RAM (Grafana ~330, VictoriaMetrics ~60).

- [x] Exporters del host Proxmox (2026-10-08): `node_exporter` del paquete Debian y `proxmox/bin/textfile-metrics.sh` en vez de `zfs_exporter`/`smartctl_exporter` (no están en trixie; el script usa `smartctl -n standby` y no despierta discos).
- [x] Alertas (2026-10-08): 17 reglas en 3 grupos (disponibilidad, recursos, almacenamiento); circuito Alertmanager → Telegram probado con una alerta de prueba.
- [x] Dashboard propio «Homelab — resumen» (`dashboards/resumen.py` → `cluster/resumen.json`), home de Grafana.
- [x] Login de Grafana con el JWT de Cloudflare Access (todos los correos de la política entran como admin).

**Pendiente:**
- [x] Revisado 2026-10-14: 530 M filas, 196 MB de datos (215 MB con snapshots) en ~6 días ≈ 33 MB/día → ~3 GB a 90 días, 10 % de la quota. Sin cambios de retención ni drops.
- [x] Alertas de la primera semana revisadas (2026-10-14). Todas respondieron a hechos reales: `NodoCaido`/`TargetCaido` y
  `DeploymentIncompleto` (cloudflared, pingvin, node-odx-1) por el cambio planificado 104 → 105 del 2026-10-11 09:52–11:06;
  `SwapHostProxmox` antes del drop-in de `qemu.slice`; `DiscoSectoresNuevos` en `sdd` (WD 2 TB de ~89 500 h, pool
  `scratch`) por `Current_Pending_Sector` 0 → 1 el 2026-10-13. Único ajuste: `DiscoCaliente` en HDD/SSD de 50 a 55 °C
  (en el scrub llegaron a 51–53 °C, dentro de especificación).
- [x] Vigilar `sdd` (cerrado 2026-11-29): `Current_Pending_Sector` volvió a 0, sin sectores reasignados y `scratch`
  ONLINE. Si reaparece avisa `DiscoSectoresNuevos`; entonces sacarlo de `scratch` (recrear el pool solo con `sdc`; es
  desechable).
- [ ] Retomar `security-audit` (secret `midas-cookies`, ya eliminado del cluster) si hace falta; no es parte del monitoreo.

## 6. GitOps con Flux

Plan completo en fases: `docs/PLAN-FLUX.md` (2026-10-15).

- [x] Flux 2.9.6 instalado (2026-10-16, fase 3): instalación propia en `cluster/flux/flux-system` con deploy key de
  solo lectura, no `flux bootstrap`.
- [x] `sops-age` en `flux-system` y `decryption` en las 9 Kustomizations con secretos (Component `solo-flux/`).
- [x] Adopción (2026-10-16, fase 4): 28/28 Kustomizations activas, una por carpeta hoja de `cluster/`. Un merge a
  `main` es el despliegue; `kubectl apply -k` ya no se usa.
- [x] Fase 5 de `docs/PLAN-FLUX.md` (2026-10-16): errores de Flux a Telegram, estado en los commits de GitHub y
  `FluxSinReconciliar` en vmalert.
- [ ] Fases 6–8 de `docs/PLAN-FLUX.md`: prueba de fallas, prune y automerge, `hl.py inventario`.
- [ ] Decidir si se borran `cluster/kustomization.yml` y los `kustomization.yaml` de capa (`00-infrastructure/`…): son
  de la época de `kubectl apply -k`, Flux no los usa y la raíz no incluye immich, minecraft, claude-remote ni
  postgresql (el CI los valida igual).

## 6b. Actualizaciones con Renovate (2026-10-15)

`renovate.json` en la raíz: PR los sábados (06–12, hora de Chile), agrupados en `monitoreo`, `utilidades`,
`cloudflare`, `immich`, `media` y `cnpg-respaldos`; los saltos mayores llevan la etiqueta `mayor` y nunca se proponen
saltos mayores de Postgres. CUDA, el device plugin y WebODM (por digest) son mensuales. **Sin automerge** hasta la fase 7
de Flux; mergear un PR de Renovate ya es desplegarlo (Flux lo aplica).
Dry-run local (Node 24+ o `npm_config_engine_strict=false`):
`npx --package renovate@44 -- renovate --platform=local --dry-run=full` (solo lee archivos con commit).

- [x] Las 17 imágenes `latest`/sin tag fijadas a la versión que corría (resuelta por digest); WebODM por digest.
- [x] GitHub App de Renovate instalada en `koshiro/homelab-config` (2026-10-15).
- [x] Tags fijos aplicados (2026-10-15): 17 Deployments reiniciados con la misma versión; 0 pods con problema y sitios públicos en 200.
- [x] Primera tanda (2026-10-15, corrida manual): monitoreo (VictoriaMetrics/vmalert v1.154.0, Grafana 13.2.4) y
  cloudflared-webs 2026.10.1 mergeados y aplicados. Pendiente de revisar: #69 (digest nuevo de WebODM) y el resto
  del Dependency Dashboard (#72).
- [x] La app de Mend funciona (2026-10-15 19:34: PR #73–#84). Fuera del horario del sábado los PR se piden
  marcando su casilla en el Dependency Dashboard (#72); en horario los abre sola. El merge sigue siendo manual
  (automerge en la fase 7 de Flux); desde 2026-10-16 lo aplica Flux al mergear.
- [ ] Fase 7 de Flux: automerge de `monitoreo`, `utilidades` y `cloudflare` en parches y menores.
- [x] El operador CNPG está versionado como HelmRelease `cnpg` (chart 0.26.0 = CNPG 1.27.0, 2026-10-16).
- [ ] Renovate todavía no lo ve: el manager `flux` solo mira `gotk-components.yaml` por defecto. Sumar
  `cluster/00-infrastructure/cnpg/helmrelease.yaml` a su `managerFilePatterns` (y probar con el dry-run local).

## 7. IoT

- [x] Mosquitto/Meshtastic (cerrado 2026-11-29): el broker está en `cluster/apps/mqtt/` (ver su README).

## 8. Documentación

- [ ] Rehacer `docs/` cuando el cluster esté estable: `docs/guides` tiene numeración duplicada (09_, 10_), varias guías describen estado antiguo (ArgoCD, TrueNAS). Estructura propuesta: `docs/arquitectura.md`, `docs/operacion/` (apagado, respaldos, SOPS), `docs/apps/<app>.md`, `docs/runbooks/`.
- [ ] Revisar `docs/RESILIENCIA-POST-APAGON-ANALISIS.md`, `docs/RESUMEN-ACCIONES-RESILIENCIA.md`, `docs/OVERSEERR-INTERMITENCIA-SOLUCION.md`, `docs/storage_optimization_audit.md` → integrar o eliminar.
- [ ] Los docs de `docs/guides/` (salvo `08_plex_remote_access_setup.md`), `docs/runbooks/`, `docs/security/` y los análisis de resiliencia/Overseerr **no están versionados**: `~/.gitignore_global` ignora `docs`. Decidir qué se versiona (`git add -f`) y qué se archiva.
- [x] Limpieza 2026-10-01: eliminados playbooks de TrueNAS/one-off (`*truenas*`, `create_vms`, `mount_nfs`, `revert_nvidia_driver`, `shutdown_proxmox`, `resize_vm_disks`), 15 scripts obsoletos (TrueNAS, resiliencia, Plex one-off), manifiestos sin uso (`nfs-csi-driver`, HelmRelease de Traefik, dashboards/exporter/secret de TrueNAS, KSOPS) y restos Helm de Immich.

## 9. Otros

- [x] **webodm**: se mantiene con una sola instancia (webapp, worker, broker, db y un nodo de procesamiento `node-odx-1`, todos con 1 réplica). Los 3 PVC `local-path` (db, media, nodeodm) son necesarios; los 3 PV viejos de NFS se borran con el paso 3.
- [x] Plex y la suite *arr levantados sobre el pool nuevo (2026-10-03). ComfyUI de vuelta con modelos. (Ollama + Open WebUI reactivados 2026-09-30; usan local-path.)
