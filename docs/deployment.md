# Deployment guide

This guide takes you from nothing to a working copy of the platform, on your own computer or on a server. You do not need to know the project. You need a terminal, and about half an hour for the first install, most of it spent waiting for downloads and builds.

The platform lets researchers upload social-media datasets (authors and posts as CSV files) and run analyses on them. In this version they are emotion and sentiment scoring, and questionnaires that a language model answers about each author. Topic modeling has screens, but its analysis code is not in this version yet. Every score is a research estimate of what a text expresses. It is never a diagnosis of the person who wrote it.

Everything is installed by one script, `./setup.sh`, which asks a few questions and does the rest.

## Choose a mode

**Local** is for trying the platform on your own computer. The site runs at `http://localhost:8080` (you can pick another port) and can be opened only from that computer. There is no domain and no HTTPS. Your data stays on the machine, and it is kept between runs.

**Server** is for a lab that wants a site its members can open from their own computers. It runs on a domain you own, over HTTPS, and the script can get a free certificate and renew it for you. Several people can use it at once.

If you are not sure, start with local. You can install a server later; each installation has its own data (see [Second installation](#second-installation-on-the-same-machine)).

## Local mode

### What you need before you start

- A computer with enough memory for Docker: 12 GiB or more, or 20 GiB or more with a local language model for questionnaires (see [The local language model](#the-local-language-model)). The system itself needs 11 GiB, and 18 GiB with that model. With less, the site works, but the script says that an analysis of a large dataset may be stopped.
- Free disk space for the emotion models (about 2.5 GB) and your datasets. Each CSV file you upload can be up to 5 GB. The local language model also needs room for about 5 GB of model and a 3.5 GB Docker image.
- Git.
- Docker with Compose 2.24 or later (the `docker compose` command, not the old `docker-compose`; a recent Docker Desktop or Docker Engine has it):
  - **Windows:** [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the WSL 2 backend. Run everything in this guide inside a WSL terminal (for example Ubuntu), not in PowerShell. In Docker Desktop, turn on Settings > Resources > WSL integration for your distribution. Clone the repository inside the WSL file system (your home folder), not under `/mnt/c`, which is slow.
  - **macOS:** [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/).
  - **Linux:** [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin. Your user must be allowed to run Docker without `sudo` ([post-install steps](https://docs.docker.com/engine/install/linux-postinstall/)).
- Docker running before you start the script.
- `openssl` (installed by default on macOS, WSL Ubuntu and most Linux systems).
- A free port for the site: 8080 by default, or any from 1024 to 65535. The platform publishes only the site, on `127.0.0.1`, so nothing outside your computer can reach it. The API and the database are not published.
- On native Linux, `sudo`, unless your user id is 1000 (the first user on most systems). The script runs `sudo chown -R 1000:1000 data models` so the app can write there. Docker Desktop on Windows and macOS needs no `sudo`.

### What the script does for you

- Checks Docker, Compose and the ports, and changes nothing until every check passes.
- Writes the settings file `.env`, with a random database password and random secrets (one signs sessions, one encrypts the LLM API keys that users save). You never type or remember them.
- Builds and starts all the services: the site, the API, the database, the job queue and the workers.
- If you say yes, runs a local language model for questionnaires with Ollama.
- Asks whether users may also choose outside language models, which receive the posts. The default is no.
- Offers the optional features and turns on the ones you choose.
- Creates your first admin account.
- Makes the site start again by itself when Docker starts, for example after a reboot.

Nothing is installed on your computer outside Docker, except the folders `data/` and `models/` in the repository.

## Server mode

### What you need before you start

These are your part. The script checks them at the start and stops with a message if one is missing, but it cannot create them for you.

- **A server running Ubuntu LTS**, with a user that has `sudo`. The script refuses any other system. Recommended size: 18 GiB of memory or more with a local language model, or 11 GiB without one. With less, the script says that an analysis of a large dataset may be stopped. More cores and memory let more analyses run at the same time, and the script fits the system to the machine. For example, 16 cores and 32 GiB with the local model run up to 10 questionnaires and 2 emotion analyses at once. An NVIDIA GPU with 8 GB or more makes the local model much faster, and is optional: see [A GPU for the local model](#a-gpu-for-the-local-model). Add disk for the emotion models (about 2.5 GB), the language model (about 5 GB, plus a 3.5 GB Docker image) and datasets: the two CSV files of one upload can be up to 10 GB together, and the platform also needs room to convert them and keeps the converted copy.
- **Docker Engine with Compose 2.24 or later** installed. The script does not install it, because installing software with `sudo` on your server is your decision. Follow the official guide: [Install Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/). Then let your user run Docker without `sudo` ([post-install steps](https://docs.docker.com/engine/install/linux-postinstall/)), and log out and in again.
- **Git** and **openssl** (`sudo apt install git openssl`), and **cron** (`sudo apt install cron`, present on most servers) if you want the nightly backup.
- **A domain name** with a DNS record (A, or AAAA for IPv6) that points to the server's public address. For example `analysis.example.org`. The script looks the name up and stops if it does not resolve or points somewhere else.
- **A way to get a certificate.** Pick one:
  - **Let's Encrypt (free):** ports 80 and 443 must be open to the internet. Check your firewall and, on a cloud provider, the security group. Let's Encrypt reaches the server on port 80 to check that the domain is yours. If the domain has CAA records, they must allow `letsencrypt.org`.
  - **Your own certificate files**, for a server that can be reached only inside a network or a VPN, where Let's Encrypt cannot reach port 80. Ask your IT department for a certificate file with its full chain and the matching private key, as PEM files in one directory on the server. The domain must match the certificate. Renewing them is up to you. Port 443 must be open to your users.
- Ports 80, 443, 8000 and 5433 free on the server. Nothing else (another web server, for example) may use them. Ports 8000 (API) and 5433 (database) are published on `127.0.0.1` only.

### What the script does for you

- Checks the system, Docker, `sudo`, the ports, the DNS record and your certificate files, and changes nothing until every check passes.
- Writes `.env` with generated passwords and secrets, and sizes that fit the machine and the share of it you choose.
- Gives the folders `data/` and `models/` to the user the app runs as (user id 1000), with `sudo`. The script names the command before it runs it.
- Builds and starts all the services, set to restart after a reboot.
- With Let's Encrypt: starts a `certbot` container that requests the certificate, renews it every time it is due, and makes the site switch to HTTPS within a minute. You install nothing on the server for it.
- With your own certificate: serves the files you point to, and picks up a replaced file within a minute.
- If you say yes, runs a local language model for questionnaires with Ollama.
- Asks whether users may also choose outside language models, which receive the posts. The default is no.
- Offers the optional features and creates your first admin.
- If you say yes, schedules a nightly backup of the database.
- Waits until HTTPS is on.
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

It first moves the folder to the newest released version, because the code you downloaded may have changes that are not released yet. Git then says that you are on no branch ("detached HEAD"), which is expected.

The script asks for the mode first, then checks the machine (Docker, and on a server the system, `sudo` and the ports), then asks the rest. A server asks for your `sudo` password at that check. Some answers are checked as you give them: the DNS record right after the domain, and your certificate files right after their names. Nothing is changed until all checks pass. Press Enter to accept the default shown in `[brackets]`.

Here are the questions, in the order they come.

| # | Question | Mode | What to answer |
| --- | --- | --- | --- |
| 1 | `Mode (local or server)` `[local]` | both | `local` or `server`. |
| 2 | `Port for the site (http://localhost:<port>)` `[8080]` | local | A free port from 1024 to 65535. If it is lower or taken, the script asks again. |
| 3 | `The site's domain, without https://` | server | For example `analysis.example.org`. Without `https://` and without a path. The script then checks the DNS record. |
| 4 | `Does <address> reach this server? (y/n)` `[n]` | server | Asked when the domain's address is not on any of the server's network interfaces. That is normal on most clouds (AWS, GCP, Azure), where the public address is translated by the network, so the script cannot compare. Answer `y` if the address it shows is your server's public address. Answering `n` stops the script. The script stops if it can see that a record points elsewhere. If the server's own `/etc/hosts` names the domain, it asks `Does the DNS record of <domain> point at this server's public address?` instead; answer the same way. |
| 5 | `Certificate (letsencrypt or own)` `[letsencrypt]` | server | `letsencrypt` for a server reachable from the internet. `own` for your own files. |
| 6 | `Contact email for the Let's Encrypt account` | server, `letsencrypt` | An address you read. Let's Encrypt does not warn before a certificate expires, so this is for account notices only. |
| 7 | `Do you accept it? (y/n)` `[n]` | server, `letsencrypt` | The Let's Encrypt Subscriber Agreement, at the link the script shows. Answering `n` stops the script. Run it again and choose `own` if you cannot accept. |
| 8 | `Directory that holds the certificate files (absolute path)` | server, `own` | For example `/etc/ssl/analysis`. |
| 9 | `Certificate file with its full chain, inside that directory` `[fullchain.pem]` | server, `own` | The file name. The script checks that it is a PEM file, matches the key, is for your domain and has not expired. |
| 10 | `Private key file, inside that directory` `[privkey.pem]` | server, `own` | The file name. |
| 11 | `Run a local language model? (y/n)` | both | Questionnaires need a language model. `y` runs one on this machine with Ollama, so posts never leave it. `n` leaves questionnaires with the outside providers of the next question, if you allow any. The script says what it recommends and why, and Enter takes that: yes when the machine has 18 GiB of memory or more. See [The local language model](#the-local-language-model). |
| 12 | `Outside providers to allow, separated by spaces (Enter for none)` | both | Questionnaires can also run on models of OpenRouter or Groq, each user with their own API key there. **Posts then leave your machine:** a run on such a model sends the authors' posts to that provider, which may store them or train on them. Press Enter to allow none, or type `openrouter`, `groq` or both. See [Outside language models](#outside-language-models). |
| 13 | `How much of this computer may the system use?` | both | Choose from up to three options: most of it, about half, or as little as possible. Each says when it fits, how many analyses it can run at the same time, and the most it can use. Enter takes the recommended one. A summary follows, and Enter accepts it, `b` goes back, and `p` lets more analyses run at once, for a larger group. An option that your machine cannot hold is not shown, and with only one left you see just the summary. You can change it later: [Changing how much the system uses](#changing-how-much-the-system-uses). |
| 14 | `Set up email now? (y/n)` `[n]` | both | Email is only for the "Forgot password" link. Without it an admin resets passwords on the Admin page. Answer `n` to skip. On `y` it asks for the SMTP server, port (`587` for STARTTLS or `465` for TLS), user name and password (not shown). For Gmail, use an app password. Details are in [`infra/README.md`](../infra/README.md#password-reset-email-gmail). The SMTP server is a name such as `smtp.gmail.com`. A user name or password with the character `'` is refused, and the script asks again. |
| 15 | `Turn on the nightly backup? (y/n)` `[y]` | server | Dumps the database every night at 03:00. See [Backups](#backups). |

After these questions the script writes `.env` and starts the services. This takes several minutes the first time, because it builds the images. With a local model it also waits for the model to download. Then it asks two more things.

| # | Question | What to answer |
| --- | --- | --- |
| 16 | `Features to turn on, separated by spaces (Enter for none)` | The script lists the optional features with a description. Type the keys you want, for example `emotions questionnaires`, or press Enter for none. Leave `topics` off: its analysis is not in this version. You can change this later on the site. A feature that needs a setting you did not give (password reset by email needs the SMTP server) is listed as not offered. |
| 17 | `Admin email`, `Admin full name`, then the password twice | Your first admin account. The password has 10 to 128 characters, English letters, numbers and symbols only, and must differ from the email. It is not shown while you type. If something is wrong, the script says what and asks again. |

### 3. What happens next

- **Local:** the script prints `Done. The site is at http://localhost:8080`, then how to stop it and start it again, and you can open the site.
- **Server with the nightly backup:** right after the admin, the script takes a first dump and adds a line to your user's crontab. Lines already in your crontab are kept. It prints `Scheduled for 03:00 every night.`
- **Server with Let's Encrypt:** the script prints `Waiting for HTTPS (up to 3 minutes)...`. The certificate usually arrives within a minute or two, and the script then prints `HTTPS is on.` and `Done. The site is at https://<your domain>`. If it does not arrive in time, see [Troubleshooting](#troubleshooting).
- **Server with your own certificate:** the script prints the same `Waiting for HTTPS` line and `HTTPS is on.`, usually at once, because nginx turns HTTPS on as soon as it starts and finds the files. The script checks that nginx has turned HTTPS on, not that a browser can reach the site, so also check that port 443 is open to your users.

### 4. First login

Open the address the script printed, and log in with the admin email and password from question 17. As admin you can:

- **Admin > Users:** create accounts for the lab's members. Each new user gets a temporary password that you hand over, and they choose their own at the first login.
- **Admin > Features:** turn optional features on and off (next section).

A researcher then creates a project (Projects > New project), adds members (Members > Add member), uploads a dataset (Datasets > Upload dataset) and runs an analysis from the project's pages. The upload takes two CSV files, one with the authors and one with the posts, and asks which column holds which field. An authors file can have one column that labels each author's population, such as a profession. Analyses compare up to four populations.

## Turn features on and off

Some parts of the platform are optional. Open **Admin > Features** (admins only). Each row shows the status:

- **Off:** hidden from the site, and its runs cannot start. Its data stays, and turning it on again brings everything back.
- **Setting up:** the feature is preparing the server. A progress bar shows how far it is. The page refreshes by itself.
- **Needs setup:** the feature is on but something is missing, and the row says what. For a feature with a setup job, such as emotions, **Run setup** tries again.
- **Ready:** it works, and new runs can start.

The features are:

| Feature | What it does | What it needs |
| --- | --- | --- |
| Emotions and sentiment | Scores every post for 28 emotions and for sentiment, with models that run on your own machine. Posts do not leave it. | About 2.5 GB of disk. Turning it on starts a setup job that downloads the models from Hugging Face and verifies them. It runs in the background on the heavy worker and can take a while. You can keep using the site. |
| Questionnaires | A language model reads each author's latest posts and answers a questionnaire about them. Includes a questionnaire library and a short demo questionnaire. | A language model: the local one, or an outside provider you allow (both below). |
| Topic modeling | Not available yet. Its pages show when it is on, but its analysis code is not in this version. | Leave it off. |
| Password reset by email | Users who forgot their password get a reset link. | The SMTP settings in `.env` (question 14). |
| New version notice | Tells admins when a new version is out (see [Update](#update)). On from the start, so the script does not offer it. | Internet access to `api.github.com`. Without it there is no notice, and the site works as usual. |

Accounts, projects, datasets and runs are always on.

A feature's menu and pages show while it is on, ready or not. A feature that is off is hidden.

While a feature is on but not ready (Setting up or Needs setup), past results stay readable, but no run can be started or resumed. The page where you start a run says `New runs can't start yet.` with the reason, and the start button is disabled. Stopping or cancelling a run that is already queued or running still works. This happens, for example:

- **Questionnaires**, while the language model is still downloading, or while `ollama` is not answering.
- **Emotions**, while the models are downloading for the first time, and again after an update that changes the model versions. `./setup.sh` starts that setup again by itself, and earlier results stay readable while it runs.

### The local language model

Questionnaires need a language model: a local one, described here, or an [outside one](#outside-language-models). The one the platform runs is `llama3.1:8b`, through [Ollama](https://ollama.com), on your own machine, so posts never leave it. It takes about 7 GiB of memory. On the processor it answers for one author at a time, so it is slow: it can take minutes per author. On a GPU it is much faster and can answer for several at once. Llama 3.1 is under Meta's [Llama 3.1 Community License](https://www.llama.com/llama3_1/license/), which includes an acceptable use policy. It is not an open-source license. The platform does not ship the model: your installation downloads it, and by running it you accept that license.

The model downloads when the services first start, about 5 GB. A failed download is retried. Until the model is ready, Admin > Features shows Questionnaires as Needs setup, with the reason, and no new questionnaire run can start.

If you answered `n` and want the model later, change this line in `.env`:

```
LLM_MODELS='[{"provider":"ollama","model":"llama3.1:8b","label":"Llama 3.1 8B (local)"}]'
```

and run `./setup.sh` again. To remove it, set `LLM_MODELS='[]'` and run the script again. Questionnaires then have only the outside models you allow, if any. The `ollama` container that was already running is not stopped by that, so stop it yourself: `docker compose <files> --profile ollama stop ollama` (see [Stop, start and look at the logs](#stop-start-and-look-at-the-logs)). Then run `./setup.sh resize`, because the model changes how much memory is left for the rest. See "Local LLM" in [`infra/README.md`](../infra/README.md#local-llm-ollama).

### A GPU for the local model

The script looks for an NVIDIA GPU by itself. It uses one with 8 GB of free memory or more, and shows how much of that memory the model may take before you accept. Without such a GPU the model runs on the processor. The emotion analysis does not use a GPU yet.

Docker needs two things to use the GPU: the NVIDIA driver, and on Linux the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). The script does not install them. If the computer has a GPU that Docker cannot use, it says so with Docker's reason and continues on the processor. After you fix it, or add a GPU later, run `./setup.sh resize`.

To keep the GPU for other programs, set `OLLAMA_GPU=no` and `OLLAMA_NUM_PARALLEL=1` in `.env` and run `./setup.sh`. An update keeps that. If another program often needs the GPU's memory, do that too: when the model does not fit, part of it runs on the processor and it becomes slow. The next `./setup.sh resize` chooses the GPU again.

A model may answer slightly differently on a GPU than on the processor. To compare runs with each other, make them all on the same one.

### Outside language models

Users can also run questionnaires on models of [OpenRouter](https://openrouter.ai) and [Groq](https://groq.com). These are faster than a local model and need no memory on your machine, so they also suit a machine that cannot run one.

**The posts leave your machine.** A run on such a model sends its authors' posts and the questionnaire to that provider, a third party. The provider, or the company that runs the model for it, may store the posts or use them to train models. Allow a provider only if your data policy and ethics approval permit it. The site says so before every such run starts or resumes, and a local model is always the one chosen at first.

No provider is allowed until you turn it on. An installation from before this setting also has none. To change it, edit this line in `.env` (add it if it is missing) and run `./setup.sh` again:

```
LLM_PROVIDERS=openrouter,groq
```

Use one name, or both with a comma. An empty value allows none. A wrong name stops the API from starting, and its log says which name is wrong. After you remove a provider, its models and its field in Settings disappear, and its unfinished runs can resume only with another allowed provider of the same model. The keys that users saved stay encrypted in the database and work again if you allow it again.

Each user adds their own API key in Settings > LLM account, and pays the provider. Whoever resumes a run uses their own key from there on.

Some models are on from the start. In the same place each user can turn any of them off, and turn on more models of an allowed provider, for themselves only. This needs no change in `.env` and no admin approval. The details of a model there, and the run form, say when it was not tested, as most were not: it may not return the format a run needs, and the quality of its scores is unknown.

| Provider | On from the start | Cost | To consider in your account there |
| --- | --- | --- | --- |
| OpenRouter | GPT-6.3 Astra, GPT-6.2 Sol and GPT-6 Luna; Claude Opus 5.6, Sonnet 5.6 and Haiku 5.5; Gemini 4 Carbon, Gemini Helium and Gemini 3.5 Flash Lite; Grok 4.7; Muse Wonder; Mistral Large 4; DeepSeek V4.1 Flash; Qwen4 Max; GPT-OSS 120B and 20B; GLM 5.3 and Gemma 4 31B | GLM 5.3 and Gemma 4 31B are free up to a daily limit. The others are paid, from the credit in the user's account, and the site shows each price | Keep prompt logging off. The [privacy settings](https://openrouter.ai/settings/privacy) can limit which companies get the posts, for example by requiring ZDR (zero data retention). Most popular models then stop working, so this is each user's choice. Keep default plugins off in the [plugin settings](https://openrouter.ai/settings/plugins), web search above all: a plugin can send words of the posts to another service. The platform turns web search off in every request, but "Prevent overrides" there wins over it. OpenRouter itself screens every request for child sexual abuse material, and may keep what it flags. |
| Groq | GPT-OSS 120B and 20B | The account decides: a free plan with a daily limit, or paid | The data controls have a Zero Data Retention setting. |

On 28/12/2026 Groq's free plan allowed about 100 requests and 200,000 tokens a day for each of the two models in the table. OpenRouter allowed 50 requests a day to its free models, or 1,000 for an account that has bought at least $10 of credit in all. A questionnaire takes one request per author. The run form and Settings > LLM account show how much is left when the provider reports it; for Groq this is what its last reply said, so it is unknown until the first run. When the limit is used up, the run stops with a message that says when to try again, and keeps the authors it finished. A project member can then resume it, with the same provider or with another allowed one that offers the same model.

A run on a paid account sends up to 8 requests at the same time, so it ends sooner. To change that number, add `LLM_PARALLEL_REQUESTS` to `.env` with a number of at least 1, and run `./setup.sh` again. A run on a free plan always sends one at a time, because a free plan allows only a few requests a minute. On Groq every run starts that way, and speeds up once the first reply shows that the account pays.

To change a setting in `.env`, for example to add email later, edit the file and run `./setup.sh` again. Then turn the feature on in Admin > Features.

## Update

When a new version is out, admins see a notice on the site. **Admin > Version** shows the version you run, what is new, and the command that installs it. To check, your server asks GitHub for the newest version when an admin opens the site, at most once a day. It sends nothing about your installation or its data. To stop that, turn off New version notice in Admin > Features. An installation from before the first version has no notice until its next update.

To update, run the script again from the repository folder:

```bash
./setup.sh
```

On an existing installation it asks nothing. It:

- keeps `.env`, the database, `data/` and `models/`. The one thing it may add to `.env` is a generated secret that a new version needs and an older installation lacks, such as `API_KEYS_SECRET`. It says so, and it never replaces one that is there;
- moves the code to the newest version, and starts again with that version's `setup.sh`. Changes that are not in a version yet are not installed. It never goes back to older code: an installation that already has newer changes stays as it is until a version has them;
- rebuilds and restarts the services (the database is migrated automatically);
- starts the setup again for a feature that is on and needs it after the update, such as new model files;
- asks for the first admin only if the first install stopped before creating one;
- does not change how much of the machine the system uses. If the machine changed since that was decided, it says so and names `./setup.sh resize`;
- does not change the nightly backup. To turn it on later, follow "Install, once" under Backups in [`infra/README.md`](../infra/README.md#backups).

Before the first version is released, the script installs the newest code.

If you changed files in the repository, the script may stop with `could not move to version`. Undo your changes (`git status` lists them) and run it again.

To get every change as soon as it is merged, before it is in a version, for example on a server where you try changes, run `git checkout main`, set `UPDATE_CHANNEL=main` in `.env` (add the line if it is missing), and run `./setup.sh`. For a new installation, start it with `UPDATE_CHANNEL=main ./setup.sh`. Such an installation is not told about new versions. To go back, set `UPDATE_CHANNEL=releases`.

The mode (local or server) is set by the first run and cannot be changed by running the script again. To use the other mode, make a second installation, below.

Never rename or move an installation's folder. The database is tied to the folder name, so a renamed or moved folder starts with a new, empty database while the lab's data stays in the old one. The site then looks freshly installed and asks for a first admin. Moving the folder back brings the data back.

Never delete or move away the `.env` of an installation that holds data. The database keeps the passwords it was created with, and a new `.env` would have different ones, so the site would not start. If the script finds a database or `data/` but no `.env`, it stops and says so. Put the old `.env` back and run `./setup.sh` again.

### Changing how much the system uses

Run this when the machine got more memory, cores or a GPU, when more people use the site, or when the system should take less:

```bash
./setup.sh resize
```

It asks the same question as the installation, starting from your current choice, and shows what would change. It writes `.env` only after you say yes, and keeps the file from before as `.env.before-resize`. That copy holds the same passwords and secrets, so treat it like `.env`.

The changes start to work when the services restart, so it asks whether to do that now. A restart stops the analyses that are running. Each keeps what it finished, and someone presses Resume run on its page to continue it. An installation from before this command existed can use it too.

To set one value yourself, such as how many emotion analyses run at once, edit it in `.env` and run `./setup.sh`. An update keeps your value. The next `./setup.sh resize` replaces it, after showing it and asking. The values are listed under "Server settings" in [`infra/README.md`](../infra/README.md#server-settings).

### Second installation on the same machine

Docker names an installation's database volume after the folder it is in. So a second clone must have a different folder name, and the first installation must stay where it is:

```bash
git clone https://github.com/amitdvash/social-population-analysis.git spa-second
cd spa-second
./setup.sh
```

If you clone into a folder with the same name (in another parent folder), the script finds the first installation's database and stops without changing anything. Do not work around that: the two would share one database. Pick another folder name.

Two installations can run at the same time in these cases:

- Two local installations, with different site ports. They publish only their own site port.
- A local and a server installation, as long as the local site port is not 8000 or 5433, which the server uses.

Two server installations cannot, because both need ports 80, 443, 8000 and 5433.

## Backups

### Server: the nightly backup

If you answered `y` to question 15, `infra/backup-db.sh` runs every night at 03:00 from the crontab of the user who ran `./setup.sh`. It writes `~/backups/postgres/<database>-<date>.dump` in that user's home, keeps 7 days, and logs to `~/backups/postgres/backup.log`. Nothing sends an alert when it fails, so check the log from time to time:

```bash
tail -n 20 ~/backups/postgres/backup.log
ls -lh ~/backups/postgres
```

It covers **the database only**: users, projects, dataset records and run records. These are still your job:

- **`data/`** in the repository folder: the uploaded datasets and result files.
- **`.env`:** the database passwords, the secret that signs sessions, and `API_KEYS_SECRET`, which encrypts the LLM API keys that users save. A database dump holds those keys only encrypted and does not contain the secret, so a dump without its `.env` cannot bring them back. Keep `.env` out of git and out of chat.

The dumps sit on the same disk as the database. Copy them, `data/` and `.env` to another machine, or use your provider's disk snapshots. A backup on the same disk does not survive the disk. You do not need to back up `models/` or the language model, because they download again.

To restore a dump, follow "Test a restore" and "Restore the database" under Backups in [`infra/README.md`](../infra/README.md#backups). Read it through before you start: a restore replaces the whole database.

### If `API_KEYS_SECRET` is lost or changed

The LLM API keys that users saved can no longer be read. Nothing else is lost: accounts, projects, datasets and results do not depend on it. If you have an old copy of `.env`, put its `API_KEYS_SECRET` line back in place of the current one, not next to it, and run `./setup.sh`. Keys that were saved under the newer secret must then be entered again. Otherwise run `./setup.sh`, which generates a new secret when the line is missing, and ask the users to enter their keys again in Settings > LLM account. That page still shows the end of an old key until its user replaces it, because the end is stored separately.

### Local: your job

A local installation has no nightly backup. To back it up, keep a copy of `data/`, `.env` and a dump of the database, taken while the site is running:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml exec -T db \
    sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backup.dump
```

The restore guide in `infra/README.md` is written for a server. It has not been tried on a local installation.

## Stop, start and look at the logs

The commands need the compose files of your mode. Run them in the repository folder.

| Mode | Files to add after `docker compose` |
| --- | --- |
| Local | `-f docker-compose.yml -f docker-compose.local.yml` |
| Server, Let's Encrypt | `-f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt` |
| Server, own certificate | `-f docker-compose.yml -f docker-compose.prod.yml` |

With a local language model, add `--profile ollama` as well, and `-f docker-compose.gpu.yml` when `.env` has `OLLAMA_GPU=yes`. Without it, `stop` leaves the model running. A local installation prints its exact `stop` and `up -d` commands at the end of the script.

For example, to stop a local installation:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml stop
```

- **Stop:** `docker compose <files> stop`. Your data stays.
- **Start again, without updating:** `docker compose <files> up -d`. Running `./setup.sh` also starts everything, but it first updates the code to the newest version and rebuilds, so use it only when you want an update. Both a server and a local installation start by themselves when Docker starts, for example after a reboot, unless you stopped them with `stop`: then they stay stopped until you run `up -d`. On Ubuntu, Docker starts at boot by default.
- **Status:** `docker compose <files> ps`.
- **Logs:** `docker compose <files> logs -f --tail=100 <service>`. The services are `api`, `worker-light`, `worker-heavy`, `nginx`, `db`, `redis`, with a local model `ollama`, and with Let's Encrypt `certbot`. Leave `<service>` out to see all of them.

Do not run `docker compose down -v`. The `-v` deletes the database. Plain `down` is safe but not needed.

## Troubleshooting

### Checks before anything is changed

If a check fails, the script prints `Nothing was changed. Fix the following, then run ./setup.sh again:` and a list. Fix every item, then run it again.

| Message starts with | What to do |
| --- | --- |
| `Docker is not installed` | Install Docker from the link in the message. The script does not install it. On Windows, this message also appears when you run the script in WSL and Docker Desktop's WSL integration is off: turn it on for your distribution in Docker Desktop (Settings > Resources > WSL integration), and open a new terminal. |
| `Docker Compose v2 ... is missing`, or `Docker Compose <x> is too old` | Install the Compose plugin, or a newer Docker. `docker compose version` must work and show 2.24 or later. |
| `Your user cannot use Docker` | Run `sudo usermod -aG docker $USER`, then log out and log in again. |
| `Docker is installed but not running` | Start Docker Desktop, or on Linux `sudo systemctl start docker`. |
| `openssl is missing` | `sudo apt install openssl`. |
| `Server mode runs only on Ubuntu LTS` | Use an Ubuntu LTS release, or use local mode. |
| `sudo is missing`, or `sudo did not work` | Ask the server's administrator for `sudo` rights. Native Linux in local mode needs it too, when your user id is not 1000. |
| `Port <n> is already in use` | Something else uses that port. On Linux, `sudo ss -ltnp 'sport = :<n>'` shows what. Stop it. These ports are checked on a server (80, 443, 8000 and 5433, all fixed). In local mode only the site port is checked, as you answer, and you can choose another. |
| `<domain> does not resolve` | Create the DNS record, wait until it is visible (`getent hosts <domain>` on the server), and run the script again. DNS changes can take minutes to hours. |
| `The A record of <domain> points to ..., but this server's IPv4 addresses are ...` (or `The AAAA record ... IPv6`) | A record points at another machine. Point it at this server. For an AAAA record you do not use, delete it, because visitors and Let's Encrypt use every record. |
| `Point the DNS record of <domain> at this server's public address.` or `Create a DNS record (A, or AAAA) that points <domain> at this server.` | You answered `n` when the script asked whether the domain's record reaches this server. Create or fix the record, wait until it is visible, and run the script again. |
| `This folder already holds an earlier installation ..., but no .env` | The folder has a database or `data/` from an earlier installation. Put that installation's `.env` back and run `./setup.sh`, which updates it and keeps the data. For a new installation, use a folder with another name. Do not delete the database to get past this unless you mean to lose the lab's data. |
| `crontab is missing, so the backup cannot be scheduled` | `sudo apt install cron`, then run the script again, or answer `n` to the backup. |
| `The certificate file ... does not exist`, `is not the key of the certificate`, `is not for <domain>`, `has expired` | Fix the files, and check the paths you gave. Both files must be PEM, inside the directory you named. |

### While installing

- **The services did not start.** In local mode the script prints `Stopped: the services did not start`, with the command that shows each service's log. On a server, `infra/deploy.sh` prints `The deploy failed: see the error above` and the command that shows the logs of the API, the workers and Ollama. The usual reasons are a build that ran out of disk or memory, or a port taken after the check. Fix the cause, then run `./setup.sh` again. Because `.env` now exists, the script updates the installation instead of asking again. If a setting is wrong (a busy site port, for example), correct that line in `.env`. Do not delete `.env`: the database keeps the passwords in it.
- **`the local model is set to use the GPU, and Docker cannot use one here now`.** The GPU, its driver or the NVIDIA Container Toolkit no longer works, for example after a driver update. Fix it (often a restart of the server), or run `./setup.sh resize` to move the model to the processor.
- **The language model did not download in time.** The deploy fails if the download does not finish within about 30 minutes, or fails 10 times. The `ollama` container keeps trying. Watch `docker compose <files> --profile ollama logs -f ollama`, and once it says `downloaded`, run `./setup.sh` again. The machine needs to reach `registry.ollama.ai`.
- **`the folder's path contains a ' character, which the crontab line cannot hold`.** The backup is not scheduled. Add the line by hand, as "Install, once" under Backups in [`infra/README.md`](../infra/README.md#backups) describes, or install in a folder without `'` in its path.
- **`the first dump failed` while turning on the backup.** The crontab line is added anyway. Run `./infra/backup-db.sh` to see the reason. Your user must be able to run Docker without `sudo`.
- **The script stopped after the services started, and no admin exists.** Run `./setup.sh` again. It offers the features and asks for the admin.
- **`Waiting for HTTPS` ends with `Everything else is installed and running, but Let's Encrypt has not issued the certificate yet`.** The platform is installed and answers on port 80 only. Usual causes, as the script lists them: the DNS record does not point at this server yet, port 80 is closed to the internet (a firewall or your cloud's security group), or the domain has CAA records that do not list `letsencrypt.org`. Read the reason:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt logs -f certbot
  ```

  The `certbot` container tries again every hour. After you fix the cause, try at once:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile letsencrypt restart certbot
  ```

  HTTPS turns on within a minute of success. Do not keep retrying by hand in quick succession: Let's Encrypt limits failed attempts.
- **`could not move to version`, or `git pull failed`.** You changed files in the repository. Undo the changes, and run the script again.
- **`could not get the list of versions`.** The machine cannot reach GitHub. To start the system without updating, use `up -d` (see [Stop, start and look at the logs](#stop-start-and-look-at-the-logs)).
- **With your own certificate, `nginx has not turned on HTTPS: it cannot find or read the certificate files`.** Check `TLS_CERT_DIR`, `TLS_CERT_FILE` and `TLS_KEY_FILE` in `.env`, run `./setup.sh` again, and read nginx's log: `docker compose -f docker-compose.yml -f docker-compose.prod.yml logs nginx | grep tls.sh`.
- **`.env exists but was not written by ./setup.sh`.** The folder has a `.env` from another setup, without `SETUP_MODE`. If this folder already runs the system with it, keep it, add `SETUP_MODE=local` or `SETUP_MODE=server`, and run again. Do not move it away once the folder has a database: a new `.env` would not match it.
- **`When everything runs together it needs up to <n> GB of memory, more than the <m> GB here.`** The site works, but an analysis of a large dataset may be stopped for lack of memory. Run large ones one at a time. Or give Docker more memory (Docker Desktop: Settings > Resources, on Windows the WSL 2 limit) or use a bigger server, and then run `./setup.sh resize`.

### After installing

- **`API_KEYS_SECRET is missing or shorter than 32 characters` in the log of `api` or a worker, or Compose says `add API_KEYS_SECRET to .env`.** The installation is from before this setting existed, or the line was removed. Run `./setup.sh`, which adds a generated one. If the line is there but too short, replace its value with the output of `openssl rand -hex 48`.
- **The site does not open.** Run `docker compose <files> ps`. Every service should be `running` or `healthy`. Look at the log of the one that is not. The `api` runs the database migrations first, and until it is healthy the site is not served.
- **The emotions setup failed, or stays on Needs setup.** Admin > Features shows the reason. The server needs to reach `huggingface.co`. If it is blocked, copy the model files from another machine, as [`infra/README.md`](../infra/README.md#emotion-models) describes, and press Run setup.
- **`New runs can't start yet.` on a run page.** The reason follows the message, and Admin > Features shows it too. For questionnaires it is, for example, `No language model can answer yet` (the model is still downloading, or `ollama` is not running) or `No language model is configured`. See [The local language model](#the-local-language-model).
- **A run failed or was interrupted.** Look at the log of `worker-light` or `worker-heavy`. A heavy worker that runs out of memory is stopped by Docker, which is the memory warning above. After you fix the cause, open the run and press Resume run, so it continues where it stopped.
- **A run stopped by itself.** Its page shows the reason: the user's quota or credit at the LLM provider ended, their API key is missing or was rejected, or the company that runs the model there is busy. The server needs no fix. Any project member can press Resume run, and it then uses their own account.
- **A user forgot the password.** If email is not set up, an admin resets it in Admin > Users, and the user gets a temporary password.

## More

Maintainer operations (monitoring, backups, the database roles, nginx and the certificate in detail) are in [`infra/README.md`](../infra/README.md).
