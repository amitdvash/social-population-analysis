# Deployment guide

This guide takes you from nothing to a working copy of the platform, on your own computer or on a server. You do not need to know the project. You need a terminal, and about half an hour for the first install, most of it spent waiting for downloads and builds.

The platform lets researchers upload social-media datasets (authors and posts as CSV files) and run analyses on them: emotion and sentiment scores, questionnaires answered by an LLM, and topic modeling. Every score is a research estimate of what a text expresses. It is never a diagnosis of the person who wrote it.

Everything is installed by one script, `./setup.sh`, which asks a few questions and does the rest.

## Choose a mode

**Local** is for trying the platform on your own computer. The site runs at `http://localhost:8080` (you can pick another port) and can be opened only from that computer. There is no domain and no HTTPS. Your data stays on the machine, and it is kept between runs.

**Server** is for a lab that wants a site its members can open from their own computers. It runs on a domain you own, over HTTPS, and the script can get a free certificate and renew it for you. Several people can use it at once.

If you are not sure, start with local. You can install a server later; the two do not share data.

## Local mode

### What you need before you start

- A computer with enough memory for Docker. The emotion models need about 6 GiB for one heavy worker, and about 4 GiB more are left for everything else, so give Docker at least 10 GiB if you want to use the emotions feature. The script reads how much Docker can use and warns you if it is less.
- Free disk space for the emotion models (about 2.5 GB) and your datasets. Each CSV file you upload can be up to 5 GB.
- Git.
- Docker with Compose v2 (the `docker compose` command, not the old `docker-compose`):
  - **Windows:** [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the WSL 2 backend. Run everything in this guide inside a WSL terminal (for example Ubuntu), not in PowerShell. In Docker Desktop, turn on Settings > Resources > WSL integration for your distribution. Clone the repository inside the WSL file system (your home folder), not under `/mnt/c`, which is slow.
  - **macOS:** [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/).
  - **Linux:** [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin. Your user must be allowed to run Docker without `sudo` ([post-install steps](https://docs.docker.com/engine/install/linux-postinstall/)).
- Docker running before you start the script.
- `openssl` (installed by default on macOS, WSL Ubuntu and most Linux systems).
- Ports 8000 and 5433 free on the machine. The platform publishes its API and database there, on `127.0.0.1` only, so nothing outside your computer can reach them. The script checks both.

### What the script does for you

- Checks Docker, Compose and the ports, and changes nothing until every check passes.
- Writes the settings file `.env`, with a random database password and a random session secret. You never type or remember them.
- Builds and starts all the services: the site, the API, the database, the job queue and the workers.
- Offers the optional features and turns on the ones you choose.
- Creates your first admin account.

Nothing is installed on your computer outside Docker, except the folders `data/` and `models/` in the repository.

## Server mode

### What you need before you start

These are your part. The script checks them at the start and stops with a message if one is missing, but it cannot create them for you.

- **A server running Ubuntu LTS**, with a user that has `sudo`. The script refuses any other system. Recommended size: the script suggests worker counts from the cores and memory Docker can use. For reference, the lab's own server has 8 cores and 15 GiB of memory and runs 8 light workers and 1 heavy worker with a 6 GiB limit. The emotion models need about 6 GiB per heavy worker, plus about 4 GiB for the rest. Add disk for the emotion models (about 2.5 GB) and for datasets: each CSV file can be up to 5 GB, and the platform also stores a converted copy.
- **Docker Engine with Compose v2** installed. The script does not install it, because installing software with `sudo` on your server is your decision. Follow the official guide: [Install Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/). Then let your user run Docker without `sudo` ([post-install steps](https://docs.docker.com/engine/install/linux-postinstall/)), and log out and in again.
- **Git** and **openssl** (`sudo apt install git openssl`).
- **A domain name** with a DNS record (A, or AAAA for IPv6) that points to the server's public address. For example `analysis.example.org`. The script looks the name up and stops if it does not resolve or points somewhere else.
- **A way to get a certificate.** Pick one:
  - **Let's Encrypt (free):** ports 80 and 443 must be open to the internet. Check your firewall and, on a cloud provider, the security group. Let's Encrypt reaches the server on port 80 to check that the domain is yours. If the domain has CAA records, they must allow `letsencrypt.org`.
  - **Your own certificate files**, for a server that can be reached only inside a network or a VPN, where Let's Encrypt cannot reach port 80. Ask your IT department for a certificate file with its full chain and the matching private key, as PEM files in one directory on the server. The domain must match the certificate. Renewing them is up to you. Port 443 must be open to your users.
- Ports 80, 443, 8000 and 5433 free on the server. Nothing else (another web server, for example) may use them. The API and database ports are published on `127.0.0.1` only.

### What the script does for you

- Checks the system, Docker, `sudo`, the ports, the DNS record and your certificate files, and changes nothing until every check passes.
- Writes `.env` with generated passwords and secrets, and the worker sizes suggested for the machine.
- Gives the folders `data/` and `models/` to the user the app runs as (user id 1000), with `sudo`. The script names the command before it runs it.
- Builds and starts all the services, set to restart after a reboot.
- With Let's Encrypt: starts a `certbot` container that requests the certificate, renews it every time it is due, and makes the site switch to HTTPS within a minute. You install nothing on the server for it.
- With your own certificate: serves the files you point to, and picks up a replaced file within a minute.
- Offers the optional features, creates your first admin, and waits until HTTPS answers.
- Sets the session cookie to `Secure` and production checks on. Plain HTTP is not supported on a server, because nobody could log in.

## Install

### 1. Get the code

```bash
git clone https://github.com/amitdvash/social-population-analysis.git
cd social-population-analysis
```

### 2. Run the script

```bash
./setup.sh
```

The script first checks the machine, then asks its questions. Press Enter to accept the default shown in `[brackets]`. A server also asks for your `sudo` password once, near the start.

Here are the questions, in the order they come.

| # | Question | Mode | What to answer |
| --- | --- | --- | --- |
| 1 | `Mode (local or server)` `[local]` | both | `local` or `server`. |
| 2 | `Port for the site (http://localhost:<port>)` `[8080]` | local | Any free port. If it is taken the script asks again. |
| 3 | `The site's domain, without https://` | server | For example `analysis.example.org`. Without `https://` and without a path. The script then checks the DNS record. |
| 4 | `Is <address> the public address of this server? (y/n)` `[n]` | server | Asked only when the server has just private addresses (most clouds, where the public address is translated by the network), so the script cannot compare. Answer `y` only if the address it shows is the server's public address. |
| 5 | `Certificate (letsencrypt or own)` `[letsencrypt]` | server | `letsencrypt` for a server reachable from the internet. `own` for your own files. |
| 6 | `Contact email for the Let's Encrypt account` | server, `letsencrypt` | An address you read. Let's Encrypt does not warn before a certificate expires, so this is for account notices only. |
| 7 | `Do you accept it? (y/n)` `[n]` | server, `letsencrypt` | The Let's Encrypt Subscriber Agreement, at the link the script shows. Answering `n` stops the script. Run it again and choose `own` if you cannot accept. |
| 8 | `Directory that holds the certificate files (absolute path)` | server, `own` | For example `/etc/ssl/analysis`. |
| 9 | `Certificate file with its full chain, inside that directory` `[fullchain.pem]` | server, `own` | The file name. The script checks that it is a PEM file, matches the key, is for your domain and has not expired. |
| 10 | `Private key file, inside that directory` `[privkey.pem]` | server, `own` | The file name. |
| 11 | `Use these values? (y/n)` `[y]` | both | The script shows the suggested number of workers, the memory limit of each heavy worker and its inference threads, from the cores and memory Docker can use. Answer `y` unless you know better. On `n` it asks for each value. |
| 12 | `Set up email now? (y/n)` `[n]` | both | Email is only for the "Forgot password" link. Without it an admin resets passwords on the Admin page. Answer `n` to skip. On `y` it asks for the SMTP server, port (`587` for STARTTLS or `465` for TLS), user name and password (not shown). For Gmail, use an app password. Details are in [`infra/README.md`](../infra/README.md#password-reset-email-gmail). The user name and password cannot contain the character `'`. |

After question 12 the script writes `.env` and starts the services. This takes several minutes the first time, because it builds the images. Then it asks two more things.

| # | Question | What to answer |
| --- | --- | --- |
| 13 | `Features to turn on, separated by spaces (Enter for none)` | The script lists the optional features with a description. Type the keys you want, for example `emotions topics`, or press Enter for none. You can change this later on the site. A feature that needs a setting you did not give (password reset by email needs the SMTP server) is listed as not offered. |
| 14 | `Admin email`, `Admin full name`, then the password twice | Your first admin account. The password has 10 to 128 characters, English letters, numbers and symbols only, and must differ from the email. It is not shown while you type. If something is wrong, the script says what and asks again. |

### 3. What happens next

- **Local:** the script prints `Done. The site is at http://localhost:8080` and you can open it.
- **Server with Let's Encrypt:** the script prints `Waiting for HTTPS (up to 3 minutes)...`. The certificate usually arrives within a minute or two, and the script then prints `HTTPS is on.` and `Done. The site is at https://<your domain>`. If it does not arrive in time, see [Troubleshooting](#troubleshooting).
- **Server with your own certificate:** HTTPS turns on within a minute.

### 4. First login

Open the address the script printed, and log in with the admin email and password from question 14. As admin you can:

- **Admin > Users:** create accounts for the lab's members. Each new user gets a temporary password that you hand over, and they choose their own at the first login.
- **Admin > Features:** turn optional features on and off (next section).

A researcher then creates a project (Projects > New project), adds members (Members > Add member), uploads a dataset (Datasets > Upload dataset) and runs an analysis from the project's pages. The upload takes two CSV files, one with the authors and one with the posts, and asks which column holds which field. An authors file can have one column that labels each author's population, such as a profession. Analyses compare up to four populations.

## Turn features on and off

Some parts of the platform are optional. Open **Admin > Features** (admins only). Each row shows the status:

- **Off:** hidden from the site, and its runs cannot start. Its data stays, and turning it on again brings everything back.
- **Setting up:** the feature is preparing the server. A progress bar shows how far it is. The page refreshes by itself.
- **Needs setup:** the feature is on but something is missing, and the row says what. **Run setup** tries again.
- **Ready:** it works.

The features are:

| Feature | What it does | What it needs |
| --- | --- | --- |
| Emotions and sentiment | Scores every post for 28 emotions and for sentiment, with models that run on your own machine. Posts do not leave it. | About 2.5 GB of disk. Turning it on starts a setup job that downloads the models from Hugging Face and verifies them. It runs in the background on the heavy worker and can take a while. You can keep using the site. |
| Topic modeling | Finds the topics that a dataset's posts talk about. | Nothing. |
| Password reset by email | Users who forgot their password get a reset link. | The SMTP settings in `.env` (question 12). |

Questionnaires, projects, datasets and runs are always on. For questionnaires each user enters their own OpenRouter key under Settings to use paid models.

To change a setting in `.env`, for example to add email later, edit the file and run `./setup.sh` again. Then turn the feature on in Admin > Features.

## Update

Run the script again from the repository folder:

```bash
./setup.sh
```

On an existing installation it asks nothing. It:

- keeps `.env`, the database, `data/` and `models/`;
- runs `git pull` to get the latest code, and starts again with the new `setup.sh` if that changed it;
- rebuilds and restarts the services (the database is migrated automatically);
- starts the setup again for a feature that is on and needs it after the update, such as new model files;
- asks for the first admin only if the first install stopped before creating one.

If you changed files in the repository, `git pull` can refuse. Undo your changes or keep them on another branch, and run the script again.

The mode (local or server) is set by the first run and cannot be changed by running the script again. To use the other mode, install in a new folder.

Never delete `.env` of an installation that holds data. The database keeps the password it was created with, and a new `.env` would have a different one.

## Back up

Backup is your responsibility. The platform does not back itself up. A nightly backup is planned (issue #72) and this guide will change when it exists.

Back up these three things, when no job is running if you can:

1. **The database.** It holds users, projects, dataset records and run results. A dump from the running database:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db \
       sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backup.dump
   ```

   For a local install, use `-f docker-compose.local.yml` instead of `-f docker-compose.prod.yml`. The dump is the superuser's, so it needs no password. To restore, a new installation can load it with `pg_restore`.
2. **`data/`** in the repository folder. It holds the uploaded datasets, converted to Parquet, and the run results.
3. **`.env`.** It holds the database password and the secret that signs sessions. Keep it out of git and out of chat.

You do not need to back up `models/`, because the emotions setup downloads the files again. Copy the backups off the machine. A backup on the same disk does not survive the disk.

## Stop, start and look at the logs

The commands need the compose files of your mode. Run them in the repository folder.

| Mode | Files to add after `docker compose` |
| --- | --- |
| Local | `-f docker-compose.yml -f docker-compose.local.yml` |
| Server, Let's Encrypt | `-f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt` |
| Server, own certificate | `-f docker-compose.yml -f docker-compose.prod.yml` |

For example, to stop a local installation:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml stop
```

- **Stop:** `docker compose <files> stop`. Your data stays.
- **Start again:** `./setup.sh`. A server also starts by itself after a reboot, as long as Docker starts at boot, which it does by default on Ubuntu. A local installation does not, so run `./setup.sh` after you restart your computer.
- **Status:** `docker compose <files> ps`.
- **Logs:** `docker compose <files> logs -f --tail=100 <service>`. The services are `api`, `worker-light`, `worker-heavy`, `nginx`, `db`, `redis` and, with Let's Encrypt, `certbot`. Leave `<service>` out to see all of them.

Do not run `docker compose down -v`. The `-v` deletes the database. Plain `down` is safe but not needed.

## Troubleshooting

### Checks before anything is changed

If a check fails, the script prints `Nothing was changed. Fix the following, then run ./setup.sh again:` and a list. Fix every item, then run it again.

| Message starts with | What to do |
| --- | --- |
| `Docker is not installed` | Install Docker from the link in the message. The script does not install it. |
| `Docker Compose v2 ... is missing`, or `too old` | Install the Compose plugin, or a newer Docker. The command `docker compose version` must work. |
| `Your user cannot use Docker` | Run `sudo usermod -aG docker $USER`, then log out and log in again. |
| `Docker is installed but not running` | Start Docker Desktop, or on Linux `sudo systemctl start docker`. On Windows, if Docker is not found inside WSL, turn on WSL integration in Docker Desktop. |
| `openssl is missing` | `sudo apt install openssl`. |
| `Server mode runs only on Ubuntu LTS` | Use an Ubuntu LTS release, or use local mode. |
| `sudo is missing`, or `sudo did not work` | Ask the server's administrator for `sudo` rights. |
| `Port <n> is already in use` | Something else uses that port. On Linux, `sudo ss -ltnp 'sport = :<n>'` shows what. Stop it, or in local mode choose another site port. Ports 8000 and 5433 are fixed, and so are 80 and 443 on a server. |
| `<domain> does not resolve` | Create the DNS record, wait until it is visible (`getent hosts <domain>` on the server), and run the script again. DNS changes can take minutes to hours. |
| `<domain> points to ..., but this server's addresses are ...` | The record points at another machine. Point it at this server. |
| `The certificate file ... does not exist`, `is not the key of the certificate`, `is not for <domain>`, `has expired` | Fix the files, and check the paths you gave. Both files must be PEM, inside the directory you named. |

### While installing

- **`Stopped: the services did not start`.** The message includes the command that shows each service's log. The most common reasons are a build that ran out of disk or memory, or a port taken after the check. Fix the cause and run `./setup.sh` again. Because `.env` now exists, the script updates the installation instead of asking again.
- **The script stopped after the services started, and no admin exists.** Run `./setup.sh` again. It offers the features and asks for the admin.
- **`Waiting for HTTPS` ends with `Let's Encrypt has not issued the certificate yet`.** The platform is installed and answers on port 80 only. Usual causes, as the script lists them: the DNS record does not point at this server yet, port 80 is closed to the internet (a firewall or your cloud's security group), or the domain has CAA records that do not list `letsencrypt.org`. Read the reason:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt logs -f certbot
  ```

  The `certbot` container tries again every hour. After you fix the cause, try at once:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt restart certbot
  ```

  HTTPS turns on within a minute of success. Do not keep retrying by hand in quick succession: Let's Encrypt limits failed attempts.
- **`git pull failed`.** You changed files in the repository. Undo the changes, or keep them on another branch.
- **`.env exists but was not written by ./setup.sh`.** The folder has a `.env` from another setup. If it has no data you need, move it away and run again. Otherwise follow the message, which says how to keep it.
- **The warning about memory.** `Docker has <n> GiB of memory. The emotions feature needs about 6 GiB`. The site works, but emotion runs on large datasets may be stopped for lack of memory. Give Docker more memory (Docker Desktop: Settings > Resources, on Windows the WSL 2 limit), or use a bigger server, and run `./setup.sh` again.

### After installing

- **The site does not open.** Run `docker compose <files> ps`. Every service should be `running` or `healthy`. Look at the log of the one that is not. The `api` runs the database migrations first, and until it is healthy the site is not served.
- **The emotions setup failed, or stays on Needs setup.** Admin > Features shows the reason. The server needs to reach `huggingface.co`. If it is blocked, copy the model files from another machine, as [`infra/README.md`](../infra/README.md#emotion-models) describes, and press Run setup.
- **A run is stopped.** Look at the log of `worker-light` or `worker-heavy`. A heavy worker that runs out of memory is stopped by Docker, which is the memory warning above.
- **A user forgot the password.** If email is not set up, an admin resets it in Admin > Users, and the user gets a temporary password.

## More

Maintainer operations (monitoring, our own server, the database roles, nginx and the certificate in detail) are in [`infra/README.md`](../infra/README.md).
