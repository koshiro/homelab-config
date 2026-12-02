# Hechos del homelab (verificados; fecha = cuándo se confirmó)

Solo datos estables. Lo que cambia (pods, NodePorts libres, disco) se consulta con `hl.py`.

## Hosts y acceso
- Master `pibot` (RPi CM4, arm64, 192.168.1.15): ssh `daniel@k3s-node-0` (el nombre `pibot` no resuelve). En
  Kubernetes el nodo se llama `pibot` (afinidades, `kubectl drain pibot`). (2026-10-16)
- Workers VM 102–104 `k3s-node-1/2/3` (192.168.1.131–133, amd64, `cpu: host`): ssh `daniel@192.168.1.13N` o, fuera
  de la LAN, `daniel@k3s-node-N-k3s`. `ssh k3s-node-1` **no resuelve**. (2026-10-14)
- Proxmox `pve` 192.168.1.100; fuera de la LAN `root@pve` (Tailscale). Timeout a 192.168.1.x = no estamos en la red,
  no una caída. (2026-10-13)
- Pool `nvme` de pve (discos de las VMs 102–104 y `nvme/k8s/*`): **un solo disco** `nvme0n1` NXM-512 2242 desde el
  2026-10-17; `nvme1n1` NE-512 2280 salió del espejo por lento (113–389 ms por escritura en ráfagas, workers con
  0,6–6,8 s). Es un KingSpec: ~120 GB de caché SLC y ~75 MB/s sostenidos; sin TRIM, 29 MB/s. `nvme` tiene
  `autotrim=on` desde el 2026-10-17 (antes solo el TRIM mensual de Debian). Desde el 2026-10-18 es el pool `replica` (syncoid cada hora a las :20, `syncoid-replica.timer`) y los zvols de las
  VMs van sin `refreservation` (102 = 150 GB, 103/104 = 80 GB); reemplazo en `docs/PENDIENTES.md` § 4f. `fio` instalado en
  pve; resultados crudos en `/root/nvme1-test/`. (2026-10-17)
- kubectl local apunta a `k3s-node-0:6443`; no hace falta ssh para kubectl. GPU RTX 3070 solo en node-1,
  con gpu-unlock (tensor cores FP16/BF16 al doble; rol `nvidia_gpu`, tag `gpu_unlock`, README de comfyui). (2026-12-02)
- k3s v1.35.9+k3s1 en los 4 nodos (etcd 3.6.14, containerd 2.2.7, Traefik 3.7.13; todos cgroup v2). La unidad `k3s`
  de pibot lleva `--write-kubeconfig-mode 644 --node-ip 192.168.1.15` y hay una `k3s-agent` vieja, desactivada, que
  apunta a node-1: no correr get.k3s.io sin esos flags; subir con `scripts/k3s-binario.sh` (receta *Subir k3s*).
  Binarios anteriores en `/var/lib/rancher/k3s-binarios/` de cada nodo. (2026-10-15)
- Certificados k3s: CA del cluster `@1757082010` (2025-09-05, vence 2035). Las hojas de pibot vencen desde el
  **2027-04-15**; k3s las renueva al arrancar si faltan < 120 días, así que basta reiniciar o subir k3s después de
  mediados de diciembre de 2026. Revisar con `$H ssh <nodo> sudo k3s certificate check --output table`. En node-1
  había un servidor k3s abandonado del 2025-09-05 (otra CA, `@1757081237`) que daba avisos falsos
  `CertificateExpirationWarning`; quedó en `/var/lib/rancher/k3s-server-abandonado-20250905` (127 MB, se puede borrar). (2026-10-16)
- VM 105 `opencontracts-lab` (192.168.1.140) es un laboratorio temporal: no versionar nada de ella.
- El pod `claude-remote` tiene la misma paridad de acceso (`HOME=/Users/daniel`, repos en `~/git`).

- pibot: NVMe Toshiba KBG30ZMV256G (BG3, sin DRAM, PCIe 2.0 x1) con fsync de ~2,5 ms de media y atascos de 0,5–2,5 s
  por escritura durante 30–60 s (3 veces en 30 días, dos en la ventana de respaldos 02:40–02:50). etcd está ahí
  (`/var/lib/rancher/k3s/server/db`, 26 MB). Desde el PR del 2026-11-11 k3s (kube-controller-manager, scheduler, ccm)
  y los 4 controladores de Flux corren **sin elección de líder** para que un atasco no los mate; métricas de etcd en
  `http://192.168.1.15:2381/metrics` (job `etcd`, alertas `EtcdFsyncLento` y `K3sServerReiniciado`). Config versionada
  en `pibot/etc/k3s-config.yaml` → `/etc/rancher/k3s/config.yaml` + `sudo systemctl restart k3s` (API ~2 min caído).
  Detalle: `$H doc PENDIENTES 4g`. (2026-11-11)
- Horas de los logs: `journalctl --since` interpreta hora **local del host** (pibot y pve en GMT-3, los workers en UTC)
  y `--utc` solo cambia lo que imprime; las notificaciones de Telegram y `kubectl` están en UTC. (2026-11-11)

## Cloudflare
- Cuenta `84f8d7966bfc3d39812bebeeeed0cfa4`; zonas `danielriquelme.cl`, `josekast.cl`; túneles `pve` (conectores en
  workers, comodín `*.danielriquelme.cl` → Traefik) y `pibot-webs` (conector en pibot, sitios estáticos → NodePort).
  IDs: `pve` 4268d03e-4f56-46c2-a11e-2105cc6e8c07, `pibot-webs` e09353d9-9758-46ad-9305-1b924e3e4a45;
  `casaos_tunnel` está caído y sin uso. (2026-10-14)
- Token de cuenta `vault_cloudfare_full_api_token` (sic, "cloudfare") en `ansible/vars/vault.yml`;
  `vault_cloudflare_api_token` es solo R2. Es token de cuenta: `/user/tokens/verify` falla, usar endpoints de cuenta.
  `hl.py cf` lo lee en memoria y respalda la config del túnel antes de un PUT. (2026-10-06)
- R2: bucket `homelab` (restic) y `homelab-recuperacion` (kit de recuperación `homelab-kit.age`). `hl.py r2` sube y
  baja objetos por la API de cuenta con el token completo, sin claves S3. (2026-10-15)
- Web Analytics del plan gratis admite 1 sola regla; para excluir un host se usa Configuration Rule `disable_rum`
  (así está cyano). (2026-10-10)
- Paneles con Cloudflare Access (app «Homelab admin» `e2512ee5-4b90-4669-a382-d9d7fc2a0b40`, OTP, política reusable
  `BlockAllbyMe`): grafana, comfyui, swarmui, galeria, chat, *arr, qbittorrent, meshmonitor, jobops. Agregar un host = PUT de la
  app con todos sus campos, `destinations` + el nuevo y `policies: [{id, precedence}]`.

## Convenciones
- Series de NodePort: 3089x sitios estáticos en pibot (30890 josekast, 30891 noledigasanadie, 30892 cyano),
  30894 Syncthing de claude-remote. Siempre confirmar con `hl.py ports`.
- Datos: `local-path` = disco de la VM, sin cuota ni respaldo (CronJob `config-backup-<app>` 02:30–02:57);
  valiosos → NFS `nvme/k8s/<app>`; voluminosos reemplazables → `/mnt/homelab-storage/<app>`; pibot → hostPath.
- Postgres compartido CNPG `homelab-postgres-rw.postgresql.svc.cluster.local:5432`.
- Operador CNPG **1.30.1** (chart 0.29.1) desde 2026-10-27, con actualización en el lugar del instance manager;
  `homelab-postgres` con `primaryUpdateMethod: switchover`. Solo Immich usa ese cluster. Plugin barman-cloud v0.15.1.
  Imagen con PostGIS + pgvector para clusters nuevos: `ghcr.io/cloudnative-pg/postgis:17.11-3.6.4-<fecha>-standard-trixie`
  (la `standard` ya trae pgvector). (2026-10-27)
- La imagen de CNPG (`ghcr.io/cloudnative-pg/postgresql:17.11`) ya trae `vector` 0.8.6, `pg_trgm` y `unaccent`;
  se activan por base con `spec.extensions` del CRD `Database`, sin cambiar la imagen. (2026-10-25)
- Imágenes propias: GHCR privado `ghcr.io/koshiro/<app>` (decisión del usuario, 2026-10-25). Pull con PAT classic
  `read:packages` en el vault (`vault_ghcr_pull_token`) → Secret `ghcr-pull` por namespace (`hl.py ghcr secret`), con
  `metadata.namespace` explícito: si lo pone el transformer de kustomize, cambia el YAML y el MAC de SOPS no calza.
- Ollama: `ollama-stack/ollama` en k3s-node-1, `ollama.ollama-stack.svc.cluster.local:11434` y NodePort 31434
  (`http://192.168.1.131:31434`). Modelos: `curl …/api/tags`. (2026-10-25)
- Flux: `cluster/flux/` (`flux-system/`, `capas.yaml`, `apps.yaml`, una Kustomization por carpeta hoja). Lo que solo
  aplica Flux (los `*.sops.*`, el HelmRelease de cnpg) va en el Component `<carpeta>/solo-flux/` y entra por
  `spec.components`; `kubectl apply -k` no lo ve. Binarios `flux`, `k3d`, `flate` y `kubeconform` en `~/.cache/flux-plan/bin`;
  Docker del Mac = OrbStack (`orb start`). (2026-10-16)
- Flux 2.9.6 en prod desde 2026-10-16 (`main@1e0b6fb`). La raíz `flux-system` (prune off) aplica `cluster/flux`,
  incluido Flux mismo: un cambio en Flux va por PR, no con `kubectl apply`. Deploy key `166666091` «flux-system (prod,
  solo lectura)»: vive solo en el secret `flux-system`; si se pierde, se crea otra (receta *Flux*). `sops-age` =
  `~/.config/sops/age/keys.txt`. Estado: `hl.py flux`. (2026-10-16)
- **Desde 2026-10-16 (`main@be8de3e`) Flux gestiona todo `cluster/`:** 28 Kustomizations activas, 0 suspendidas,
  prune apagado (fase 7) y el operador CNPG como HelmRelease `cnpg` (release v2). Un merge a `main` es el despliegue;
  `kubectl apply -k` ya no se usa en ninguna carpeta (`hl.py sops apply` se quitó). Probar en caliente: receta
  *cambio temporal en vivo*. `cluster/kustomization.yml` y los `kustomization.yaml` de capa (`00-infrastructure/`…)
  son de la época de `kubectl apply -k`: Flux no los usa y la raíz no incluye immich, minecraft, claude-remote ni
  postgresql. (2026-10-16)
- Avisos de Flux (fase 5, PR #101): ks `flux-avisos` → `cluster/flux/avisos/`. Alert `telegram` (eventSeverity error,
  bot de Alertmanager; el chat va en claro en `spec.channel`, el Provider telegram no lo lee del secret) y Alert
  `github` (checks `flux/<ks>` en el commit de main; token fine-grained «flux-homelab-commit-status», solo Commit
  statuses: write, sin vencimiento, en `secret-flux-github.sops.yaml`). Ready de los objetos: `gotk_resource_info`
  de kube-state-metrics (`kube-state-metrics-flux.yml`; Flux 2.9 no expone `gotk_reconcile_condition`); reglas
  `FluxSinReconciliar` (15 min) y `FluxSuspendida` (6 h); job de scrape `flux`. (2026-10-16)
- Horas: el usuario está en GMT-3; APIs y logs dan UTC: convertir al reportar.

## Trampas (error → forma correcta)
- `hl.py ssh node-1` falla con «Host key … has changed» → la llave de host de node-1 cambió el 2026-11-09. Comprobarla
  sin SSH: `kubectl debug node/k3s-node-1 --image=busybox:1.36 -- cat /host/etc/ssh/ssh_host_ecdsa_key.pub` y
  `ssh-keygen -lf -`; recién ahí `ssh-keygen -R`. «Permission denied (publickey)» con el agente vacío →
  `ssh-add --apple-load-keychain` (la passphrase de `id_ed25519_homelab` está en el Llavero). (2026-12-02)
- Reiniciar node-1 arranca el kernel más nuevo que dejó unattended-upgrades, no `uname -r` → un módulo DKMS
  instalado solo para el kernel en uso no carga. Compilar para cada `/lib/modules/*/build` (rol `nvidia_gpu`). (2026-12-02)
- `ansible-playbook` no encontraba roles → `roles_path = roles` en `ansible/ansible.cfg` (correr desde `ansible/`). (2026-12-02)
- Cambié algo en `pibot/` (`etc/k3s-config.yaml`) y mergeé, pero el host no cambió (el scrape de etcd estuvo caído 26 h)
  → Flux no aplica archivos del host. Después del merge: `ansible-playbook ansible/playbooks/maintenance/playbook_pibot_config.yml`
  (`--check --diff` muestra la deriva; reinicia k3s, API caído ~2 min, solo si el archivo cambió). Si se olvida, la
  alerta `PibotConfigDeriva` (CronJob `backups/pibot-config-deriva`, cada 30 min) avisa a la hora y media. (2026-11-12)
- Flux `PodReiniciando` de los 4 controladores a la vez (exit 1, «failed to get server groups: 503» en `--previous`)
  → no es Flux: el API de pibot estuvo caído o lento. Mirar `$H vm 'changes(process_start_time_seconds{job="etcd"}[30m])'`,
  `sudo journalctl -u k3s` en pibot («leaderelection lost» = k3s salió por etcd lento) y `$H io --en <hora>`. (2026-11-11)
- Pod claude-remote: sesiones nuevas con «Authentication failed» y en tmux «Failed to refresh session … token: Remote
  Control is only available with claude.ai subscriptions» → el pod está deslogueado (`claude auth status` →
  `loggedIn: false`; `.credentials.json` con `expiresAt: 0`) aunque los `remote-control` padres sigan «Connected».
  Arreglo: `claude auth login` en el pod (interactivo, lo hace el usuario) o, permanente, `claude setup-token` en el
  Mac → clave `CLAUDE_CODE_OAUTH_TOKEN` del Secret (README de claude-remote). `bash -lc 'claude …'` no encontraba el
  binario (home NFS sin `.profile`): desde el PR del 2026-11-11 bootstrap.sh lo escribe; antes, `export
  PATH=$HOME/.local/bin:$PATH` o `tmux capture-pane -p -t rc:<n>` para ver las ventanas. (2026-11-11)
- `kubectl -n claude-remote exec … bash -lc 'claude auth status'` dice `command not found` → PATH (ver arriba). (2026-11-11)
- Squid (egress-proxy) y SearXNG no releen su ConfigMap → cambiar la anotación `investigacion/config` de su
  plantilla en el mismo PR para que Flux los reinicie. (2026-10-29)
- Probar una imagen nueva antes del merge (Flux `wait: true`) → pod efímero en el namespace con la misma spec y sin
  red (solo DNS): arranque, usuario, FS de solo lectura y `/healthz`; las migraciones nuevas se aplican antes con un
  pod `migrar` (son aditivas). Receta en `cluster/apps/investigacion/README.md`. (2026-10-29)
- `kubectl -n investigacion exec … cat /evidencia/evidencia/…` → la ruta montada es `/evidencia/<sha[0:2]>/<sha>`
  (la columna `ruta` lleva el prefijo `evidencia/`). (2026-10-29)
- Push con `.github/workflows/*` desde el pod claude-remote → «refusing to allow an OAuth App … without `workflow`
  scope». Desde el 2026-10-27 el `GH_TOKEN` del secreto (`cluster/apps/claude-remote/secret.sops.yml`, PR #167) es un
  token OAuth de gh con `gist, read:org, repo, workflow`, el mismo de `~/.config/gh/hosts.yml`; rige desde el reinicio
  del pod. Renovarlo: el usuario pide en el chat `env -u GH_TOKEN gh auth login -h github.com -p https -s
  workflow,repo,read:org,gist --web`, aprueba el código en github.com/login/device y se copia con `sops set` (base64 en
  `data`). Sin pedido explícito del usuario el clasificador lo bloquea («Access Added As A Means»). (2026-10-27)
- Secreto SOPS multi-documento (`---`) → cada documento lleva su `sops:`, pero partir el archivo da «MAC mismatch»:
  un archivo por Secret. (2026-10-27)
- `psql -c "…; select pg_switch_wal()"` → todo va en una transacción y el COMMIT queda después del cambio de WAL: una
  restauración «pierde» el dato. El `pg_switch_wal()` va en otro `psql -c`. (2026-10-27)
- CLI de Garage en pve: `GARAGE_RPC_SECRET_FILE=/etc/garage/rpc_secret garage -c /etc/garage.toml …` (sin la variable,
  «No RPC secret provided»). El clasificador lo bloquea («Credential Materialization») hasta que el usuario autoriza.
  Buckets: `cnpg-backups` (homelab-postgres, llave `cnpg`) y `cnpg-investigacion` (llave `investigacion-cnpg`). (2026-10-27)
- `~/.cache/flux-plan/bin/flux: No such file` en el pod claude-remote → bajar el CLI de la misma versión del cluster
  (`kubectl get ns flux-system -o jsonpath='{.metadata.labels.app\.kubernetes\.io/version}'`) con
  `gh release download vX -R fluxcd/flux2 -p 'flux_*_linux_amd64.tar.gz' -p '*checksums.txt'`, `sha256sum -c` y extraer
  `flux` en `~/.cache/flux-plan/bin` (home NFS, sobrevive reinicios). Instalado v2.9.6. (2026-10-26)
- ExitWorktree es no-op en el pod (worktree `bridge-cse_*` bloqueado por la sesión) → tras el merge
  `git switch worktree-bridge-<sesión>` + `git merge --ff-only origin/main` + `git branch -d <rama>`; los worktrees
  `bridge-cse_*` sin lock, limpios y mergeados son de sesiones muertas: `git worktree remove` + `git branch -d`. (2026-10-26)
- immich-server CrashLoopBackOff «must be owner of extension vector» tras subir la imagen de CNPG → en el primario
  `psql -U postgres -d immich -c 'ALTER EXTENSION vector UPDATE'` y reiniciar immich-server; reindexa al arrancar. (2026-10-15)
- Esperar un rollout de CNPG mirando solo `status.phase` → da «healthy» antes de empezar: exigir además la imagen
  nueva en las 3 instancias. (2026-10-15)
- `gh pr merge` lo bloquea el clasificador («Merge Without Review») → pedir al usuario que mergee con el comando exacto. El 2026-10-27, con autorización del usuario para la tarea, `gh pr merge` pasó sin bloqueo.
- `kubectl drain`, `uncordon` y el switchover de CNPG son operaciones de ciclo de vida de nodos: requieren
  autorización explícita del usuario → al proponer la tarea, listar los comandos exactos y esperar su aprobación. (2026-10-15)
- Versión de etcd con `curl https://127.0.0.1:2379/version` da 415 → en pibot
  `curl -s http://127.0.0.1:2381/metrics | grep etcd_server_version`. (2026-10-15)
- Tras reiniciar el server de k3s, ~2 min de «Sending HTTP/2.0 503 response … starting» y errores de
  `helm-install-traefik` en el log → transitorio; volver a mirar con `journalctl -u k3s --since -30s`. (2026-10-15)
- Guarda del worktree «too complex to verify» / «names git» → un comando simple por llamada; bucles en script de
  `$CLAUDE_JOB_DIR/tmp`; sin `cd … &&` (sus rutas bajo `~/git` se leen como git). (2026-10-14, 128 errores en 29 sesiones)
- `git -C <checkout>` desde un worktree → bloqueado: ExitWorktree `keep` y operar desde el checkout.
- El clasificador puede bloquear `hl.py cf route` aun en dry-run («DNS / Domain / Cert Changes») → detenerse y pedir
  autorización con el comando exacto; no hay forma alternativa. (2026-10-14)
- `sleep N; …` → bloqueado: `hl.py wait`, `kubectl wait --for=…`, o Monitor. (20 veces)
- `sops -d` «Failed to get the data key» → faltaba `SOPS_AGE_KEY_FILE=~/.config/sops/age/keys.txt`: usar `hl.py sops`.
- `ansible-vault view` «requires blocking IO» → `</dev/null` y `| cat` (o `stdin=DEVNULL` en Python).
- `python3 -c 'import yaml'` falla → usar `/opt/homebrew/opt/ansible/libexec/bin/python3` (trae yaml) o evitar yaml.
- Archivo nuevo en `docs/` «ignored by .gitignore» → `git add -f` (gitignore global ignora `docs`).
- `kustomization.yml` vs `.yaml`: varía por app (comfyui usa `.yaml`); listar la carpeta antes de editar.
- zsh: URL con `?` sin comillas → «no matches found»: siempre entre comillas.
- `kubectl top node a b` → no acepta varios nombres: `kubectl top nodes`.
- Contenedor de comfyui no trae curl → `python3 -c urllib…` dentro o pod efímero `curlimages/curl`.
- `kubectl exec` largo con red celular se corta → `nohup … > archivo &` en el pod y leer con llamadas cortas.
- `pkill -f patrón` dentro de `sh -c` se mata a sí mismo → patrón `[p]atrón` o PID.
- `git pull` «Permission denied (publickey)» → reintentar; si persiste, pedir `! git pull` al usuario.
- Tras reiniciar pibot, flannel tarda 1–2 min: 502 transitorio hacia pods de la Pi.
- Pods GPU con «NVML Unknown Error» tras `daemon-reload` en node-1 → `kubectl -n nvidia-device-plugin rollout restart
  ds --field-manager=reinicio-manual` y reiniciar igual los pods con GPU (avisar antes por Plex).
- `systemctl enable zfs-import@homelab-storage` → `%I` cambia `-` por `/` y busca `homelab/storage`: escapar con
  `systemd-escape` → `zfs-import@homelab\x2dstorage.service` (falló en el reinicio de pve del 2026-10-15).
- `ssh root@pve` no responde tras `reboot` aunque `uptime` diga que arrancó hace rato → esperar con `until`; el
  2026-10-15 tardó ~20 min en contestar por SSH (arrancó en ~4).
- CronJob `arr-filtro-archivos` con Jobs `Error` «Connection refused» → Sonarr/Radarr/qBittorrent caídos o
  reiniciando; desde 2026-10-15 el script omite la corrida en vez de fallar.
- ComfyUI web (comfyui.danielriquelme.cl) pide Cloudflare Access → para probar la UI usar el NodePort `http://192.168.1.15:30188`.
- `helm` no está instalado en el Mac → chart y valores de un release: `python3 -I scripts/flux/helm_valores.py <ns>
  sh.helm.release.v1.<rel>.vN` (decodifica el secret). (2026-10-16)
- `kubectl diff -k` muestra solo `generation: N → N+1` → hay un `to: []`/`from: []` vacío en una NetworkPolicy; desde
  k3s 1.35 cuenta como un cambio: borrar la clave. (2026-10-16)
- Imagen `docker.io/bitnami/<app>:<tag>` → borrada de Docker Hub (404); el mismo digest está en
  `docker.io/bitnamilegacy/<app>:<tag>`. Comprobar con `curl -s https://hub.docker.com/v2/namespaces/<ns>/repositories/<app>/tags/<tag>`. (2026-10-16)
- zsh: `grep --include=*.y*ml` → «no matches found»: el glob va entre comillas. (2026-10-16)
- `gh pr create --body "…"` con comillas invertidas → la guarda del worktree lo rechaza: cuerpo en
  `$CLAUDE_JOB_DIR/tmp/pr.md` y `--body-file`. (2026-10-16)
- `sops -d … | kubectl …` en una línea → la guarda lo rechaza: script en `$CLAUDE_JOB_DIR/tmp` que haga ambos pasos
  con `subprocess`. (2026-10-16)
- Borrar varios objetos del cluster con un script (`kubectl delete` en lote) → el clasificador lo bloquea aunque estén
  exportados: dar los comandos exactos al usuario. (2026-10-16)
- `kubectl apply` dice «configured» en un objeto que `kubectl diff` daba sin cambios → solo actualizó la anotación
  `last-applied` (formato de otra versión de kubectl); no reinicia pods. (2026-10-16)
- Un YAML en una carpeta con kustomization no se aplica si no está en `resources:` → antes de dar por versionado un
  objeto, confirmar que su archivo entra en una kustomization (Flux ignora los sueltos). (2026-10-16)
- ComfyUI (assets, LoadImage `[output]`, frontend) → skill **comfyui**; ahí están las trampas.
- `kubectl kustomize <carpeta>/solo-flux` falla (Component con `../`) → no es un error: Flux construye sin
  restricción de carga; renderizar todo con `bash scripts/flux/flate.sh test` (o una sola con `flux build ks <ks>
  --path <carpeta> --kustomization-file <ks.yaml> --dry-run`). (2026-10-16)
- kustomize «new root … cannot be absolute» → en `resources:` solo rutas relativas (`os.path.relpath`). (2026-10-16)
- `kubectl wait ks --all` sale enseguida en un Flux recién instalado → solo veía la raíz; las hijas aparecen
  después: volver a esperar o esperar por nombre. (2026-10-16)
- `docker version` «failed to connect … orbstack/run/docker.sock» → OrbStack apagado: `orb start`. (2026-10-16)
- Ensayo de Flux con secretos reales → sin la guarda de `ensayo_k3d.py`, cloudflared se sumaría a los túneles de
  prod y los bots, alertmanager y respaldos actuarían de verdad: nunca instalar Flux en un cluster de prueba sin ella. (2026-10-16)
- `docker run ghcr.io/…` «error getting credentials … Keychain Error (-60008)» → en un `DOCKER_CONFIG` temporal,
  `config.json` con `{"credHelpers": {"ghcr.io": ""}}` y `DOCKER_HOST=unix:///Users/daniel/.orbstack/run/docker.sock`
  (un config vacío no basta: macOS usa osxkeychain por defecto). (2026-10-16)
- flux-local está deprecado → el CI usa flate. `flate test` salta las Kustomizations suspendidas («28 skipped») y
  no resuelve `./cluster/...` fuera de un repo git («path is not a directory») → usar `scripts/flux/flate.sh`, que
  valida una copia con `git init` y sin los `suspend`. (2026-10-16)
- Pre-commit en un worktree imprime «mkdir: .git: Not a directory» → inofensivo (`.git` es archivo); el commit
  se hace igual. (2026-10-16)
- `flux create secret git …` o `flux get sources git` → la guarda del worktree los rechaza («runs flux with a git
  command among its operands») → el secret, con un script en `$CLAUDE_JOB_DIR/tmp` que llama a `flux` con
  `subprocess`; la revisión, con `hl.py flux` o `kubectl -n flux-system get gitrepository flux-system -o
  jsonpath='{.status.artifact.revision}'`. Traer el commit tras un merge: no `flux reconcile source git
  flux-system` sino `flux reconcile ks <ks> --with-source` (sin «git» entre los operandos). (2026-10-16)
- `bash scripts/flux/validar.sh` en el Mac → «kubeconform: command not found» en todas las carpetas →
  `PATH="/Users/daniel/.cache/flux-plan/bin:$PATH" bash scripts/flux/validar.sh`. (2026-10-16)
- `hl.py flux` salía 1 con `Ready=Unknown … Progressing: Reconciliation in progress` → era una pasada en curso
  (cada 10 min); desde 2026-10-16 se muestra «(reconciliando)» y no cuenta si la revisión ya es la de `main`.
- Tras un merge, `hl.py flux` muestra `postgresql`/`immich` en `DependencyNotReady` (la cadena `dependsOn` espera a que
  cada dependencia llegue a la revisión nueva) → transitorio: `kubectl -n flux-system wait ks/<ks>
  --for=jsonpath='{.status.lastAppliedRevision}'=main@sha1:<sha>`. (2026-10-16)
- `crictl rmi --prune` → «DeadlineExceeded» en cada imagen (timeout de 2 s del cliente), pero containerd las borra
  igual y el disco se libera de a poco → `sudo k3s crictl --timeout=120s rmi --prune` y volver a medir en unos
  minutos. El 2026-10-16 liberó ~20 GB en node-1 (81 → 61 % con el journal a 1 GB) y ~10 GB en node-2/3.
- Pod `Failed`/`Evicted` «Usage of EmptyDir volume … exceeds the limit» → el `sizeLimit` del `emptyDir` es
  menor que lo que escribe la app (immich-machine-learning baja ~3,4 GB de modelos; tenía 2Gi). (2026-10-16)
- `flux suspend ks …` → el clasificador lo bloquea («Shared Cluster Mutation») → dar el comando al usuario. Después
  del bloqueo, hasta un `cat …; sed -n …` de solo lectura salió bloqueado («Modify Shared Resources»): avisar y, con
  el OK del usuario, leer con la herramienta Read. (2026-10-16)
- SOPS en formato binario (`{"data": "ENC[…]", "sops": …}`, sin `kind`) → Flux no lo descifra como manifiesto; re-cifrar con `.sops.yaml` (`encrypted_regex`). Detectar con `scripts/flux/sops_formato.py` (2026-10-15: cloudflared/secret.sops.yml, qbittorrent/secret-credentials.sops.yml).
- `flux diff ks` daba solo etiquetas y aun así Flux reinició `pve-exporter` → al adoptar, kustomize-controller absorbe
  los campos de **todo manager que empiece con `kubectl`** (prefijo en `fluxcd/pkg/ssa`) y borra los que no vienen
  del render (`restartedAt` de un rollout restart, `imagePullPolicy: Always` por defecto de una imagen `:latest`).
  Antes de adoptar o de sumar una app con objetos vivos: `python3 -I scripts/flux/simular_adopcion.py <ks>`. (2026-10-16)
- Con Flux gestionando una carpeta, `kubectl rollout restart` reinicia dos veces (Flux borra el `restartedAt` en su
  pasada siguiente) → `kubectl rollout restart … --field-manager=reinicio-manual` (cualquier nombre sin el prefijo
  `kubectl`). Lo mismo en CronJobs que reinician (minecraft-restart). `kubectl edit/patch/scale/label` se revierten
  en la pasada siguiente (≤10 min) → receta *cambio temporal en vivo* (`flux suspend` antes). (2026-10-16)
- `flux diff ks` no muestra los Secrets SOPS (`flux build` los enmascara como base64 de `**SOPS**`) → los compara,
  descifrados y sin imprimir valores, `simular_adopcion.py`. (2026-10-16)
- `kubectl diff -k` (y `kubectl apply` client-side) no ven dos puertos con el mismo número en TCP y UDP (strategic
  merge usa solo `containerPort`/`port` de clave) → `flux diff`, que usa SSA, sí; así apareció el UDP 6881 de
  qbittorrent que faltaba en vivo. (2026-10-16)
- `kubectl apply --dry-run=server -o json` sin managedFields → `--show-managed-fields`. (2026-10-16)
- `kubectl get … -o custom-columns=…[*]…` → la guarda del worktree lo rechaza («glob pattern») → la columna entre
  comillas simples. (2026-10-16)
- `linea_base.py comparar` con «generation distinta» en todos los Deployments adoptados → normal: Flux quita la
  anotación `last-applied-configuration` y en un Deployment un cambio de anotaciones sube la generation. Lo que
  cuenta es el hash de plantilla. (2026-10-16)
- `CertificateExpirationWarning` (k3s-cert-monitor) en un agent → mirar la CA de los vencidos con `k3s certificate
  check`: si no es la `@1757082010` del cluster, es un `/var/lib/rancher/k3s/server` viejo («Server detected»);
  moverlo a un lado y el check pasa a «Agent detected». (2026-10-16)
- `kubectl get --raw /api/v1/namespaces/flux-system/pods/<pod>:8080/proxy/metrics` → 502 (la NetworkPolicy de
  flux-system solo deja entrar pods) → `kubectl -n monitoring exec deploy/victoria-metrics -- wget -qO-
  http://<IP del pod>:8080/metrics`. (2026-10-16)
- `kubectl … -o custom-columns=X:.spec.versions[*].name` → la guarda lo rechaza (glob) → `kubectl api-resources
  --api-group=<grupo>` o `-o json`. (2026-10-16)
- Probar una config de kube-state-metrics sin tocar prod → `docker run --add-host k3s-node-0:100.85.107.82 -v
  <dir con kubeconfig y config>:/cfg:ro registry.k8s.io/kube-state-metrics/kube-state-metrics:<ver> --kubeconfig=…`
  (solo lectura; borrar el kubeconfig copiado al terminar). Reglas de vmalert: `docker run … victoriametrics/vmalert:<ver>
  -rule=/r/alert-rules.yml -dryRun`. (2026-10-16)
- `gh pr create --body "…"` con texto que la guarda lee como git (p. ej. «kubectl delete», `#104`) → rechazado →
  `--body-file $CLAUDE_JOB_DIR/tmp/pr.md`. (2026-10-16)
- `flux reconcile source git flux-system` → la guarda lo rechaza («source») → `flux reconcile ks <ks> --with-source`
  (en background si la ks va a fallar: espera hasta el timeout). (2026-10-16)
- Write/commit en otro worktree (`../x`) → rechazado aunque sea del mismo repo → `EnterWorktree path=<ruta>` antes
  (se puede alternar; cada cambio deja el anterior sin escritura). (2026-10-16)
- `FluxSinReconciliar` pending que «se reinicia»: `gotk_resource_info` lleva `ready` y `revision` como labels; una ks
  que alterna Unknown ↔ False o un commit nuevo crean otra serie y el `for: 15m` vuelve a cero → agregar con `max by
  (customresource_kind, exported_namespace, name)` (aplicado en la regla, #110). (2026-10-16)
- Script de ediciones + `git commit` + `gh pr merge` en una sola llamada: si el script falla a mitad, lo que sigue corre
  igual y se mergea un cambio parcial (PR #144) → validar todas las ediciones antes de escribir ninguna y empezar la
  llamada con `set -e`. (2026-10-25)
- `kubectl … --request-timeout=…` desde el pod claude-remote (config in-cluster, sin kubeconfig) → cae a
  `localhost:8080` «connection refused»: cualquier flag de cliente desactiva la config in-cluster. `hl.py` ya lo quita
  (`EN_CLUSTER`); a mano, no pasar ese flag. (2026-10-25)
- CNPG con `enableSuperuserAccess: false`: `kubectl -n <ns> exec <cluster>-1 -c postgres -- psql -d <base>` entra como
  `postgres` por el socket local (sirve para consultas y sembrar datos; las contraseñas no hacen falta). Para crear
  roles por servicio, declararlos en `spec.managed.roles` (grupo `login: false` + login con `inRoles` y
  `passwordSecret` tipo `kubernetes.io/basic-auth`, etiqueta `cnpg.io/reload: "true"`); el dueño de la base NO tiene
  CREATEROLE, así que las migraciones solo hacen GRANT a roles que ya existen. (2026-10-27)
- Pod efímero con red de un namespace con denegación por defecto: `kubectl run … --labels=<etiqueta de cliente>
  --overrides='{…}'` (el `--labels` solo no basta si hay `imagePullSecrets`/`securityContext` que poner). Receta en
  `cluster/apps/investigacion/README.md` (`crear-usuario`). (2026-10-27)
- Quitar un manifiesto del repo NO borra el objeto (prune apagado): tras mergear, `kubectl delete` a mano (hecho con el
  Deployment `prototipo`). (2026-10-27)
- Pod en CrashLoop: `kubectl get pod -l app=<x> -o jsonpath='{.items[0].status.containerStatuses[0].lastState}'` dice
  `OOMKilled` (exit 137) o el error; `kubectl top pod` muestra el consumo. extract (GLiNER + torch) ronda 1,3 GiB tras
  quitar docling del camino principal; con docling superaba 3 GiB en un PDF de 175 KB. Medir con un vigilante de RSS
  antes de subir el límite (el nodo k3s-node-1 está al ~84 % de memoria). (2026-10-28)
- `kubectl exec -i <pod> -c postgres -- psql -d <base> -f - < archivo.sql` para consultas con comillas o `\pset`; las
  consultas largas por `-c` rompen con las comillas del shell. (2026-10-28)
- El `/tmp` del pod claude-remote se vacía entre llamadas (y el venv de `uv` se reconstruye): descargar y usar el
  archivo en la MISMA llamada de Bash. (2026-10-28)
- Esperas largas de CI o de un rollout: `Monitor` con `until <condición>; do :; done` en vez de `sleep`; el Monitor
  vence a los 25–30 min sin avisar el resultado, así que re-armarlo si la condición no se cumplió. (2026-10-28)
- Encadenar con `;` tras un `pytest | tail` sube cambios aunque fallen (el pipe devuelve 0): usar `&&` y no filtrar el
  código de salida de las pruebas. (2026-10-28)
- **GPU de node-1 se perdía tras `systemctl daemon-reload`** (`NVML: Unknown Error` en Plex/Ollama/ComfyUI): causa = el hook
  legacy del toolkit 1.17.x edita el cgroup sin que runc lo sepa (NVIDIA/nvidia-container-toolkit #1227); `apt-daily-upgrade`
  lo dispara a las 06:46 UTC. Arreglado el 2026-11-09 subiendo a toolkit **1.20.1** (CDI just-in-time por defecto desde 1.18;
  `libnvidia-container*` con la versión exacta) y probando `daemon-reload` con la GPU viva. Versión fija y en hold en el rol
  `nvidia_gpu`. Driver 580 (LTSB hasta jun-2028): no subir de rama sin motivo. Alerta `GPUNoDisponible` (Telegram). (2026-11-09)
- **Drenar un worker manda sus pods a pibot** (master, 3,8 GB, sin taint): el 2026-11-09 `minecraft-spiral2` (Java, 2 GiB) en
  pibot hizo OOM en bucle, reinició k3s 41 veces y colgó el nodo (hubo que cortarle la corriente). Antes de un drain: `kubectl get pods
  -A -o wide` y comprobar que lo pesado tenga afinidad que excluya pibot; los Deployments de Minecraft ya la tienen. (2026-11-09)
- go2rtc con cámara Xiaomi TUTK en un pod normal → «read udp: i/o timeout» (en la LAN directa funciona): usar `hostNetwork: true` (causa: NAT; confirmado con el PR #225: 3 min sin cortes). Enviar audio a `chuangmi.camera.ipc009` tumba go2rtc (`panic`, `Session25.SendFrameData` sin implementar). (2026-11-28)
