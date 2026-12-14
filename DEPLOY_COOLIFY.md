# Going live: Wakamaria Point on Coolify

Domain for now: `https://wakamaria.kodatechnologies.co.tz`
Repo: `https://github.com/BENETHNGOSWE/Wakamaria-Point`
Site name on the server: `wakamaria.kodatechnologies.co.tz`

The WordPress-style "upload the folder" step does not exist here. What gets
deployed is a **container image that contains your app**, and what gets moved is
a **database backup**. That is why this document has 8 phases and not 3.

Read it once before touching anything. Total time on a fresh server: 1–2 hours,
most of it the image build.

---

## Phase 0 — what the server needs

| | Minimum | Comfortable |
|---|---|---|
| vCPU | 2 | 4 |
| RAM | 4 GB | 8 GB |
| Disk | 40 GB | 80 GB |
| OS | Ubuntu 22.04 or 24.04 | same |

Coolify already being installed means this is done. Check free disk before the
build — the image build needs ~6 GB free:

```bash
df -h /
docker system df
```

---

## Phase 1 — DNS first, before anything else

In the DNS panel for `kodatechnologies.co.tz`:

```
Type: A
Name: wakamaria
Value: <the server's public IPv4>
TTL: 300
```

Verify from your Windows machine:

```bat
nslookup wakamaria.kodatechnologies.co.tz
```

It must return the server IP. Coolify cannot issue the HTTPS certificate until
this resolves, and until the certificate exists the site will not load.

---

## Phase 2 — push the deploy files

Three files now live at the **root** of the repo, because Coolify's base
directory field is easier to get right when nothing is nested:

```
apps.json               the app list the image is built from
compose.yaml            the whole stack: app, MariaDB, Redis, workers, nginx
deploy.env              the variables Coolify needs
```

They are committed on `main`. Coolify will clone this repo, so they must be on
GitHub before Phase 5. **Ask me and I will push them** — nothing is pushed
without your word.

---

## Phase 3 — the app version must match the data version

The backup you are about to restore was made by a specific commit. The image you
are about to build must be the same commit, or columns will land in the wrong
fields.

```bash
# in the repo on your Windows machine
git log --oneline -1
```

Right now that should print `9db11b8` or newer. Write the SHA down. Whatever it
prints, the build in Phase 4 uses exactly that commit, because it clones `main`.

---

## Phase 4 — build the image on the server

This is the slow part (20–40 minutes on 2 vCPU). Run it over SSH on the server,
not on Windows.

```bash
# 1. the official Frappe build recipe
git clone --depth 1 https://github.com/frappe/frappe_docker /opt/frappe_docker
cd /opt/frappe_docker

# 2. tell it which apps to bake in
cp /opt/frappe_docker/../apps.json /tmp/apps.json 2>/dev/null || true
cat > /tmp/apps.json <<'JSON'
[
  {"url": "https://github.com/frappe/frappe", "branch": "version-16"},
  {"url": "https://github.com/BENETHNGOSWE/Wakamaria-Point", "branch": "main"}
]
JSON

# 3. build
docker build \
  --secret id=apps_json,src=/tmp/apps.json \
  -f images/custom/Containerfile \
  --build-arg FRAPPE_BRANCH=version-16 \
  -t wakamaria:v1 \
  .
```

The repo is **public**, so no GitHub token is needed inside the build.

Check it worked:

```bash
docker run --rm wakamaria:v1 ls /home/frappe/frappe-bench/apps
```

You should see `frappe` and `wakamaria`. If you see an error about the app not
being found, the branch name in `apps.json` is wrong.

> If anything in the build complains that ERPNext is missing, add it to
> `apps.json` (`{"url": "https://github.com/frappe/erpnext", "branch": "version-16"}`),
> rebuild, and create the site with `--install-app erpnext` in Phase 6. The
> Wakamaria app itself only needs `frappe`.

---

## Phase 5 — the Coolify resource

In Coolify → project **WAKAMARIA POINT** → environment **production**:

1. **New Resource → Docker Compose**
2. Repository: `BENETHNGOSWE/Wakamaria-Point`, branch `main`
3. **Base Directory:** `/`
4. **Compose file:** `/compose.yaml`
5. Environment variables (paste from `deploy.env`, with a real password):

```
DB_ROOT_PASSWORD=<long random password>
WAKAMARIA_TAG=v1
SITE_NAME=wakamaria.kodatechnologies.co.tz
```

6. **Deploy.** Wait for `mariadb` to report healthy, then `configurator` to
   finish, then the rest to come up.

7. When the services are up, open the **frontend** service and set the domain:

```
Domain: https://wakamaria.kodatechnologies.co.tz
Port:   8080
```

Coolify's proxy issues the certificate from there. Do not set a domain on any
other service.

Sanity check from your machine — a JSON answer means the stack is alive, even
though no site exists yet:

```bash
curl -s https://wakamaria.kodatechnologies.co.tz/api/method/ping
```

---

## Phase 6 — create the site (once)

Find the backend container name:

```bash
docker ps --format '{{.Names}}' | grep backend
```

Open a shell in it:

```bash
docker exec -it <backend-container> bash
cd /home/frappe/frappe-bench
```

Create the site:

```bash
bench new-site wakamaria.kodatechnologies.co.tz \
  --mariadb-root-password '<the DB_ROOT_PASSWORD from Phase 5>' \
  --admin-password '<a new admin password>' \
  --install-app wakamaria \
  --no-mariadb-socket
```

`--no-mariadb-socket` matters: the database is a separate container, there is no
local socket to connect to.

Leave that shell open — Phase 7 continues in it.

---

## Phase 7 — bring the two weeks of records across

### 7a. On the Windows machine

```bat
cd C:\Users\evene\frappe-v16
bench --site mkamaria.localhost backup --with-files
```

It prints three paths. They are in:

```
frappe-v16\sites\mkamaria.localhost\private\backups\
```

You need these two:

```
<stamp>-mkamaria_localhost-database.sql.gz
<stamp>-mkamaria_localhost-files.tar     (+ private-files.tar if present)
```

### 7b. Copy them to the server

```bat
scp <stamp>-mkamaria_localhost-* root@<server-ip>:/root/wakamaria-backup/
```

### 7c. Put them inside the backend container

```bash
# on the server
docker cp /root/wakamaria-backup/. <backend-container>:/home/frappe/frappe-bench/sites/
```

### 7d. Restore, inside the container shell from Phase 6

```bash
cd /home/frappe/frappe-bench/sites
ls *.sql.gz          # the file you just copied

bench --site wakamaria.kodatechnologies.co.tz --force restore \
  ./<stamp>-mkamaria_localhost-database.sql.gz \
  --with-public-files ./<stamp>-mkamaria_localhost-files.tar \
  --with-private-files ./<stamp>-mkamaria_localhost-private-files.tar
```

The `--force` is deliberate: it replaces the empty database with your data.
**Every fixture, pick, odds, score, outcome, league, market book and a slip
review is in that file.** So are your API keys — they live in the database, not
in a config file.

### 7e. Finish the site

```bash
bench --site wakamaria.kodatechnologies.co.tz migrate
bench --site wakamaria.kodatechnologies.co.tz set-config host_name "https://wakamaria.kodatechnologies.co.tz"
bench --site wakamaria.kodatechnologies.co.tz enable-scheduler
bench --site wakamaria.kodatechnologies.co.tz set-admin-password '<new admin password>'
bench --site wakamaria.kodatechnologies.co.tz clear-cache
```

The admin password is reset because the backup carries the **dev** password,
and shipping a dev password to production is how sites get taken over.

---

## Phase 8 — prove it, then let it run

Inside the container:

```bash
# 1. does the app see the data?
bench --site wakamaria.kodatechnologies.co.tz execute wakamaria.api.list_matches

# 2. are the seven days there?
bench --site wakamaria.kodatechnologies.co.tz mariadb -e \
"SELECT DATE(kickoff) d, COUNT(*) c FROM \`tabWakamaria Match\` WHERE published=1 GROUP BY d ORDER BY d DESC"

# 3. do today's slips build?
bench --site wakamaria.kodatechnologies.co.tz execute wakamaria.api.slips

# 4. run the agent once, by hand, and watch what it publishes
bench --site wakamaria.kodatechnologies.co.tz execute wakamaria.agent.run_agent
```

Then from a browser:

| Check | Expected |
|---|---|
| `https://wakamaria.kodatechnologies.co.tz` | predictions page, sidebar, three nav items |
| Ben Rule / Grace Rule buttons | both work, Grace on its own view |
| Football slip → Today | 1.5 / 2 / 3 / 4 odds + High risk 5+ |
| Padlock in the address bar | HTTPS, valid certificate |

If the page is blank or 500: `docker logs <backend-container> --tail 100`, and
`bench --site wakamaria.kodatechnologies.co.tz clear-cache` again.

---

## The scheduler — the thing that keeps it working while you sleep

The `scheduler` service in the compose file runs `bench schedule`, and Phase 7e
turned the scheduler on for the site. That is the whole automation: no laptop,
no Windows machine, no you.

Confirm after an hour:

```bash
bench --site wakamaria.kodatechnologies.co.tz execute wakamaria.agent.diagnose
```

---

## Backups on the new server — do this the same day

The dev machine was the backup until now. It is not any more.

```bash
# nightly at 02:00, keep 14 days, on the server
docker exec <backend-container> bench --site wakamaria.kodatechnologies.co.tz backup --with-files
```

Better: Coolify → your compose resource → **Scheduled Tasks**, add a task on the
`backend` service:

```
Command: bench --site wakamaria.kodatechnologies.co.tz backup --with-files
Schedule: 0 2 * * *
```

Then copy those files off the server weekly (`scp` to your PC). A backup that
lives only on the machine it protects is not a backup.

---

## Things that will bite, in order of likelihood

| Symptom | Cause | Fix |
|---|---|---|
| Site does not load, `502` | domain set on the wrong service | domain on **frontend**, port **8080** |
| Certificate never issues | DNS not resolving yet | wait for the A record, then redeploy |
| `bench new-site` cannot reach DB | `--no-mariadb-socket` missing | re-run with the flag |
| Restore succeeds, page shows no matches | league rows not enabled | restore brought them; check `tabWakamaria League.enabled` |
| App not found during build | branch name in `apps.json` | must be `main` |
| Login works but images/CSS missing | files tar not restored | re-run the restore with `--with-public-files` |
| Agent publishes nothing | scheduler off | `enable-scheduler`, then `bench schedule` runs each minute |

---

## What this does not do yet

- No mobile app on this domain — the app comes after this is stable
- No automated off-server backup until you add the scheduled task above
- No staging site; changes are tested on the dev machine first, then deployed here
