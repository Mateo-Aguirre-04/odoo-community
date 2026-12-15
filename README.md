# Odoo Accounting (US)

A self-hosted accounting system for United States companies, built on **Odoo 18 Community** and
free [OCA](https://github.com/OCA) modules. No Enterprise licence, no subscriptions, no paid
services. One command starts it, and a setup wizard does the rest.

- [Requirements](#requirements)
- [Install and run](#install-and-run): [Windows](#windows) · [macOS](#macos) · [Linux](#linux)
- [First run: the setup wizard](#first-run-the-setup-wizard)
- [What you get](#what-you-get)
- [How it works](#how-it-works)
- [Configuration](#configuration)
- [HTTPS and access from other computers](#https-and-access-from-other-computers)
- [Backups and restore](#backups-and-restore)
- [Daily operation](#daily-operation)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)

## Requirements

| | Minimum | Recommended |
|---|---|---|
| Memory available to Docker | 2 GB | 4 GB or more |
| Free disk | 6 GB | 20 GB or more |
| CPU | 64-bit Intel/AMD or ARM (Apple Silicon) | 4 cores |
| Internet | First start only (downloads about 2 GB) | |

You need Docker with Docker Compose v2. Nothing else (no Python, no PostgreSQL). The GPU is not used.

## Install and run

This repository is private. Sign in to GitHub on the new computer with the
[GitHub CLI](https://cli.github.com/) and clone it:

```sh
gh auth login
gh repo clone Mateo-Aguirre-04/odoo-accounting-us
cd odoo-accounting-us
```

Without the CLI, use **Code > Download ZIP** on the repository page and unzip it.

### Windows

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) (it sets up WSL 2;
   reboot if asked) and start it. Wait until it says *Engine running*.
2. Get the project (see above).
3. Double-click `start.bat`, or run `docker compose up -d --build` in PowerShell.
4. Open <http://localhost:8069>.

### macOS

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) (choose Apple Silicon
   or Intel) and start it.
2. Get the project.
3. In Terminal, inside the project folder: `sh start.sh`. After a `git clone` you can also
   double-click `start.command`.
4. Open <http://localhost:8069>.

### Linux

1. Install [Docker Engine](https://docs.docker.com/engine/install/) including the
   `docker-compose-plugin` package.
2. Allow your user to run Docker, then sign out and back in:
   ```sh
   sudo usermod -aG docker $USER
   ```
3. Get the project.
4. Run `sh start.sh`.
5. Open <http://localhost:8069>.

On a server without a desktop, either use an SSH tunnel
(`ssh -L 8069:localhost:8069 user@server`, then open the URL on your own computer) or do an
[unattended installation](#unattended-installation).

The first start builds the image, which takes a few minutes.

## First run: the setup wizard

1. **Detection.** Shows the memory, processors and free disk Docker can use.
2. **Memory.** Suggests how much to give Odoo and its database. Move the slider to change it; the
   resulting settings update live.
3. **Company and sign-in.** Company name, administrator login and password, language, database name.
4. **What to install.** Module packs (see below).
5. **Backups.** Daily backup, retention in days and hour.

Press **Install and launch Odoo**. The page shows progress (usually a few minutes) and then opens
the sign-in screen. Save the **master password** shown during installation.

The wizard runs only once. Later starts go straight to Odoo.

## What you get

Odoo's accounting (invoices, bills, payments, taxes, journals) with full accounting menus, plus:

| Pack | Contents | Default |
|---|---|---|
| `reconcile` | Bank reconciliation screen | yes |
| `statements` | Import OFX, CAMT and CSV/Excel bank statements | yes |
| `reports` | General ledger, trial balance, open items, aging, partner statements, P&L and balance sheet templates | yes |
| `usgaap` | US GAAP sample chart of accounts | yes |
| `assets` | Fixed assets and depreciation, fiscal years, period locking, entry templates | yes |
| `us_extras` | Check register, 1099 types and vendors | yes |
| `ach` | NACHA files for vendor payments and customer debits | yes |
| `sales_tax` | Sales tax engine by state, county, city and ZIP, using your own rates (adds Sales) | no |
| `sales` | Sales and Purchase apps | no |

**Choose the chart of accounts at installation.** It cannot be swapped once entries exist.
With `usgaap` you get the OCA GAAP sample chart (about 120 accounts, no predefined taxes: create
your sales taxes under *Invoicing > Configuration > Taxes*). Without it you get Odoo's generic US
chart. Review either one with your accountant.

### First steps in Odoo

- **Company data:** *Settings > Companies* (address, EIN, logo).
- **Bank account:** *Invoicing > Configuration > Journals*.
- **Import a statement:** from the bank journal on the Invoicing dashboard.
- **Financial statements:** *Invoicing > Reporting > MIS Reporting > MIS Reports*, create a report
  from the *Profit & Loss (US)* or *Balance Sheet (US)* template.
- **ACH:** you need your bank's ABA routing number, the company's identification number assigned by
  the bank, and an *ACH* payment mode. Validate a test file with your bank before real payments.
  See the [OCA module documentation](https://github.com/OCA/l10n-usa/tree/18.0).
- **Sales tax engine:** *Settings > Invoicing > US Sales Tax Engine*. Set the liability account and
  load your nexus states and rates. See its
  [documentation](https://github.com/OCA/l10n-usa/tree/18.0/l10n_us_sales_tax_engine).

## How it works

```
 browser ──http://localhost:8069──►  odoo  ──►  db (PostgreSQL 16)
 LAN     ──https (optional)──────►  https (Caddy) ──► odoo
                                     backup ──► ./backups  (+ optional encrypted second copy)
```

| Service | Role |
|---|---|
| `init` | Runs once per start: fixes permissions on the shared volume |
| `odoo` | Runs the wizard on the first start, then Odoo |
| `db` | PostgreSQL; waits for the settings computed by the launcher. Not exposed to the host |
| `backup` | Daily backup of database and attachments |
| `https` | Optional reverse proxy with TLS and real-time notifications |

On every start `launcher/launcher.py` reads the saved settings and writes `odoo.conf`, the
PostgreSQL parameters and the backup settings into a shared volume. Memory is divided between
PostgreSQL cache and Odoo worker processes (`launcher/plan.py`). With little memory Odoo runs as a
single process.

```
launcher/          wizard, sizing logic and database setup
scripts/           database, backup and HTTPS start scripts
config/Caddyfile   HTTPS proxy
oca-repos.lock     OCA repositories pinned to exact commits
Dockerfile         official odoo:18.0 image + the OCA modules
```

Your data lives in Docker volumes (`odoo-accounting_pgdata`, `odoo-accounting_odoo-data`), not in
the project folder.

## Configuration

Copy `.env.example` to `.env` (Windows: `copy .env.example .env`; macOS/Linux:
`cp .env.example .env`), edit it and run `docker compose up -d`.

| Variable | Meaning |
|---|---|
| `MEMORY` | Total memory for Odoo + PostgreSQL, e.g. `4g`. Overrides the wizard's choice |
| `ODOO_PORT`, `ODOO_BIND` | Port and interface of the plain HTTP access |
| `BACKUP_COPY_DIR`, `BACKUP_PASSPHRASE` | Encrypted second copy of backups |
| `COMPOSE_PROFILES=https`, `SITE_ADDRESS`, `HTTPS_PORT`, `TLS_MODE` | HTTPS |
| `DB_PASSWORD` | Internal database password; set only before the first start |

`MEMORY` sizes Odoo and PostgreSQL; it is not a hard Docker limit. On Windows and macOS the hard
limit is that of Docker's virtual machine (*Docker Desktop > Settings > Resources*, or
`.wslconfig` on Windows with WSL 2). After changing `MEMORY`, run
`docker compose up -d --force-recreate`.

### Unattended installation

Set these in `.env` **before the first start**; no wizard appears:

```ini
MEMORY=4g
ODOO_ADMIN_EMAIL=admin@yourcompany.com
ODOO_ADMIN_PASSWORD=choose-a-long-password
COMPANY_NAME=Your Company LLC
# optional: all, or a comma separated list of packs
ODOO_PACKS=
```

It installs in English with default packs.

## HTTPS and access from other computers

In `.env`, using the server's own IP address or host name:

```ini
COMPOSE_PROFILES=https
SITE_ADDRESS=192.168.1.50
HTTPS_PORT=8443
```

Run `docker compose up -d`, then open `https://192.168.1.50:8443` from any computer on the network.
Allow the port in the server's firewall. HTTPS starts only after the installation has finished, so
the wizard is never exposed.

With `TLS_MODE=internal` the certificate comes from a local authority, so browsers warn the first
time. To remove the warning, export the root certificate and import it as trusted on each computer:

```sh
docker compose cp https:/data/caddy/pki/authorities/local/root.crt .
```

With a public domain pointing to the server, set `SITE_ADDRESS` to it, `TLS_MODE` to your email
and `HTTPS_PORT=443` to get a Let's Encrypt certificate.

## Backups and restore

A backup (database + attachments) is written to `backups/` once a day.

```sh
docker compose exec backup sh /scripts/backup.sh now      # back up right now
```

**Encrypted second copy** (recommended: another disk). In `.env`:

```ini
BACKUP_COPY_DIR=E:/odoo-backups
BACKUP_PASSPHRASE=a-long-passphrase-you-keep-safe
```

Run `docker compose up -d`, then test with `backup.sh now`. Store the passphrase outside this
computer: **without it the encrypted copies cannot be opened.** Check that the disk is connected;
if the folder does not exist, Docker creates an empty one on the local disk.

**Restore** (replaces the current data):

```sh
docker compose stop odoo https
docker compose run --rm backup restore /backups/FILE.tar.gz
# or an encrypted copy:
docker compose run --rm backup restore /backups-copy/FILE.tar.gz.gpg
docker compose up -d
```

To move to another computer: install and finish the wizard there with the **same database name**,
copy the backup file into its `backups/` folder and restore it.

## Daily operation

```sh
docker compose stop                    # stop
docker compose up -d                   # start
docker compose logs -f odoo            # logs
docker compose --profile https down -v # DELETE ALL DATA (keeps backups/)
```

**Update:** make a backup, then `git pull` and `docker compose up -d --build`. If OCA modules
changed, upgrade them from *Apps*. To move an OCA repository to a newer version, edit its commit in
`oca-repos.lock`. `docker compose build --pull` picks up Odoo's latest 18.0 patches.

## Troubleshooting

| Problem | Solution |
|---|---|
| *Cannot connect to the Docker daemon* | Start Docker Desktop, or on Linux `sudo systemctl start docker` |
| *Port is already allocated* | Set another `ODOO_PORT` (or `HTTPS_PORT`) in `.env` |
| The page does not load | `docker compose ps` and `docker compose logs odoo` |
| Installation failed | The page shows the log; press *Try again* |
| Containers are killed or very slow | Lower `MEMORY`, or give Docker's virtual machine more memory |
| Forgot the master password | `docker compose exec odoo grep admin_passwd /shared/odoo.conf` |
| Build fails downloading modules | Check the internet connection and run it again |

## Known limitations

- No automatic bank feeds: statements are imported from files.
- Checks can be recorded, but there is no US check print layout.
- Sales tax rates are yours to load and keep current; no external rate service is configured.
- Do **not** install `l10n_us_gaap_mis_report` from *Apps*: on Odoo 18 its *US Balance Sheet* and
  *US Income Statement* show wrong figures. Use the templates ending in *(US)*.
- Without the `https` profile, real-time notifications do not work when Odoo runs several processes.

## What has been tested

On Windows 11 with Docker Desktop (Intel/AMD): wizard and unattended installation with all packs,
sign-in, invoice PDF, general ledger, the four financial statement templates, HTTPS and WebSocket,
backup, encrypted copy, restore and scheduled backup.

**Not tested:** macOS, Linux hosts, ARM processors, Let's Encrypt, generating a real ACH file and
calculating tax with the sales tax engine.

## Licences

Odoo Community is LGPL-3. Each OCA module has its own licence (mostly AGPL-3 or LGPL-3), downloaded
from its repository when the image is built.
