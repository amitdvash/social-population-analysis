# Demo video script

A screen recording of about 7 minutes that shows a new lab installing the platform from nothing and using it once. It follows [`docs/deployment.md`](deployment.md). If the guide or `./setup.sh` changes, check the script against them before recording.

The video has four parts: what you need (about 1 minute), the server install on a clean VM and first use of the site (about 5 minutes), and local mode with the closing (about 1 minute). Narration is written to be read aloud: short sentences, no jargon.

## Preparing the recording

### The clean VM

The point of the video is to show that it works from zero, so use a machine that has never seen the project.

1. Create an Ubuntu LTS server (24.04 or the current LTS), in a cloud or on your own computer in a VM. A cloud VM with a public address is best, because Let's Encrypt must reach it. Give it the size the guide suggests: 24 GiB of memory or more, so the script suggests the local language model and prints no warning. It needs Docker to have 18 GiB and rounds down, so an 18 GiB VM is not enough. Leave enough disk for the emotion models (2.5 GB), the language model and its image (about 8.5 GB), the built services and the sample dataset.
2. Open ports 80 and 443 to the internet in the VM's firewall or the cloud's security group. Keep port 22 for SSH.
3. Create a DNS record (A) for a domain you control, for example `demo.<your domain>`, pointing at the VM's public address. Check from your own computer that it resolves (`nslookup demo.<your domain>`) before you record. A new record can take a few minutes to be visible.
4. Log in to the VM over SSH and install what the guide says you need, in the order the video's opening lists it. Do this before recording, or record it as a separate scene if you want to show it:
   - Docker Engine and the Compose plugin, from the official guide: https://docs.docker.com/engine/install/ubuntu/
   - Run Docker without `sudo`: https://docs.docker.com/engine/install/linux-postinstall/ (then log out and in).
   - `sudo apt install git openssl cron`.
5. Do not clone the repository yet. The clone is on screen in scene 3.
6. Take a snapshot of the VM at this point. If a take goes wrong, restore the snapshot instead of cleaning up by hand. Note that a snapshot restore keeps the DNS record valid only if the address does not change.
7. A Let's Encrypt certificate for the same domain can be requested only a few times a week. If you record several takes on the same domain, use a different subdomain for each take, or you may be refused.

### The sample dataset

Use a small synthetic dataset that you create yourself. Do not use real lab data, and do not use real people's posts.

The upload takes two CSV files with a header row. You choose the column names, because the upload screen asks you to map them.

`authors.csv`, one row per author:

| Column | Meaning |
| --- | --- |
| `author_id` | A unique id, for example `a01`. Required. |
| `username` | A made-up name. Optional. |
| `role` | The population of the author, such as `doctor` or `nurse`. Optional. At most four different values. |

`posts.csv`, one row per post:

| Column | Meaning |
| --- | --- |
| `post_id` | A unique id, for example `p001`. Required. |
| `author_id` | The id of an author in `authors.csv`. Required. A post with an unknown author is dropped. |
| `text` | The post's text. Required. A post with empty text is dropped. |
| `created_at` | When it was posted. Required. Use ISO text such as `2026-03-14T09:30:00Z`, or Twitter's own format, or seconds since 1970. A row that cannot be read is dropped. |
| `lang` | The language code, such as `en`. Optional. |

A good size: 20 authors in two populations (10 `doctor`, 10 `nurse`) and 200 to 400 short posts written by you in English, with a mix of moods ("Long shift, but a patient thanked me today" and "Short staffed again, I am exhausted"). Small enough that the emotion run finishes while you talk, and big enough that the charts are not empty. Add two or three bad rows on purpose, for example a post whose `author_id` is not in `authors.csv`, so the ingestion report shows rejected rows.

Copy the two files to the computer you record from, and keep them in a folder you can find fast in the browser's file picker.

### Rehearse once

Run the whole flow once on a throwaway VM, with a timer, before the real take. This tells you how long the waits are. The first build takes several minutes, and the language model (about 5 GB) and the emotion models take longer to download. You will cut these waits in editing, so record continuously and do not talk over them.

### Screen and recording settings

- **Terminal:** font size 18 to 20 points, dark text on a plain background, a window about 100 columns wide. Clear the screen (`clear`) before each scene. Turn off any prompt theme that is noisy.
- **Browser:** a clean profile with no extensions and no bookmarks bar. Zoom 125 percent. Window 1920 by 1080, or 1280 by 720 recorded at 1080p.
- **Local take:** the script suggests the local model only when Docker has 18 GiB or more. On a smaller computer it prints `Recommended: no` and the default is `n`: keep it, and say so in the narration. With less than 11 GiB it also prints a memory warning in the summary of the sizes, so give Docker at least 12 GiB (Settings > Resources, on Windows the WSL 2 limit).
- **Privacy:** hide notifications. Do not show your real email in the browser. Use an address like `admin@demo.example`. The admin password is typed hidden, but use a throwaway one anyway, and delete the VM after.
- **Recorder:** any screen recorder (OBS Studio is free). Record the screen at 1080p, 30 frames a second, with the microphone on a separate track so you can re-record the narration without redoing the screen.
- **Voice:** record the narration in a quiet room after the screen capture, reading the text below while you watch the video. It is easier than doing both at once, and the waits can be cut first.
- **Pace:** do each action, then pause for a second so the viewer can read the screen. Move the mouse slowly and deliberately. Zoom in on the terminal when the script prints a question.

## Script

Durations add up to 7:00. Waits (the build and the language model download in scene 7, the rebuild in scene 17, the certificate in scene 9, the model download in scene 11, the analysis run in scene 14) are cut in editing, with a caption such as "about 5 minutes later", and are not counted.

### Part 1: What you need

| # | Scene | Duration | On screen | Narration |
| --- | --- | --- | --- | --- |
| 1 | Server needs | 0:30 | Title card, then a list: Ubuntu LTS server with sudo. Docker Engine with Compose 2.24 or later. A domain with a DNS record pointing to the server. Ports 80 and 443 open to the internet, or your own certificate files. | This video installs the population analysis platform for your lab. For a server, you bring four things. An Ubuntu LTS server where you have sudo. Docker, from Docker's own guide. A domain name that points to the server. And ports 80 and 443 open to the internet, for a free HTTPS certificate. If your server is only reachable inside a network, bring your own certificate files instead. |
| 2 | Local needs | 0:20 | A list: Docker Desktop (Windows with WSL 2, or macOS), or Docker Engine on Linux. A free port for the site. | To try it on one computer, you only need Docker. On Windows, use Docker Desktop with WSL, and run the commands inside WSL. No domain is needed. One script does the rest. Let's start with the server. |

### Part 2: Server install

| # | Scene | Duration | On screen | Narration |
| --- | --- | --- | --- | --- |
| 3 | Clone and start | 0:25 | SSH terminal on the clean VM. `docker compose version`, then `git clone https://github.com/amitdvash/social-population-analysis.git`, `cd social-population-analysis`, `./setup.sh`. | This is a new Ubuntu server, with Docker installed. We clone the repository and run the script. It checks the machine first, and changes nothing until every check passes. |
| 4 | Mode and domain | 0:30 | Type `server`. Type the sudo password. Type the domain. If the script asks `Does <address> reach this server?`, type `y` (most cloud VMs are behind NAT, so expect it). | We choose server mode. The script asks for the sudo password once. Then our domain. It checks the DNS record. On most clouds it cannot see the public address, so it asks us to confirm. We say yes. |
| 5 | Certificate | 0:25 | Press Enter for `letsencrypt`. Type an email. Show the agreement link. Type `y`. | For the certificate we keep Let's Encrypt. It is free and renews itself. We give an email and accept the agreement. With your own files, you choose "own" here. |
| 6 | Model, workers, email, backup | 0:35 | `Run a local language model? (y/n) [y]`: Enter. `Outside providers to allow`: Enter for none. `How much of this computer may the system use?`: Enter, and Enter again at the summary. `Set up email now?`: Enter for no. `Turn on the nightly backup? (y/n) [y]`: Enter. | Questionnaires need a language model. We run one on our own server, so posts never leave it. It is Llama 3.1, under Meta's license. We allow no outside provider. We let the system use most of this server, and skip email. And we turn on the nightly backup of the database. |
| 7 | Build | 0:10 (cut from several minutes) | Terminal scrolling. Caption: "about 5 minutes later". | The script writes the settings, with random passwords, builds everything, and downloads the language model. The first time takes a while. |
| 8 | Features and admin | 0:30 | The feature list. Type `emotions questionnaires`. Then the admin email, name, and the password twice (hidden). "Admin ... created." | It lists the optional features. We turn on emotions and questionnaires. The emotion models download in the background. Then the first admin account: an email, a name, and a password of at least ten characters, typed twice. |
| 9 | Backup and HTTPS | 0:15 (cut) | "Turning on the nightly backup", "Scheduled for 03:00", then "Waiting for HTTPS", then "HTTPS is on." and the "Done" lines. | It takes a first backup and schedules the next ones. Then it waits for the certificate. When it arrives, the site switches to HTTPS, and the script prints the address. |

### Part 3: Using the site

| # | Scene | Duration | On screen | Narration |
| --- | --- | --- | --- | --- |
| 10 | Log in | 0:10 | Browser at `https://<domain>`. Zoom on the padlock. Log in. | Here is the site, on our domain, over HTTPS. We log in as the admin. |
| 11 | Admin > Features | 0:25 | Admin, Features. The Emotions row shows "Setting up" with a progress bar. Cut to "Ready". | Emotions is setting up. This is the model download, in the background. When it says Ready, new runs can start. An admin can turn features on or off here at any time. Off hides a feature. It never deletes data. |
| 12 | Create a project | 0:10 | Projects, New project, name "Hospital staff demo", Create. | Now a researcher's work. We create a project. Members are added here, and an admin creates their accounts under Users. |
| 13 | Upload a dataset | 0:35 | Datasets, Upload dataset. Choose both files, name it. Map columns, pick `role` as Population. Upload dataset. Show the ingestion report. | A dataset is two files, authors and posts. We choose both, and say which column is which. The role column becomes the population, so we can compare doctors and nurses. The report shows what was kept, and what was rejected and why. |
| 14 | Run an analysis | 0:25 | Emotions, Run emotion analysis, choose the dataset, Start run. Show progress, then cut to done. | Now we run emotions on this dataset. It runs on your own server, and the posts do not leave it. |
| 15 | Results | 0:25 | The Emotions page: scores by population. Hover over a chart. | Here are the scores per population. They are research estimates of what the texts express. They are not a diagnosis of the people who wrote them. |

### Part 4: Local mode and closing

| # | Scene | Duration | On screen | Narration |
| --- | --- | --- | --- | --- |
| 16 | Local mode | 0:45 | A WSL or Mac terminal with Docker Desktop running. `git clone`, `cd`, `./setup.sh`. Enter for `local`, Enter for port 8080, Enter at the model question (its default depends on the memory), Enter twice for how much of the computer to use, Enter for no email. Cut the build. Enter for no features. Admin details. Open `http://localhost:8080`. | Local mode is the same script. We choose local and keep the port. No domain, no certificate, and no backup question. When it finishes, the site is at localhost, port 8080, on this computer only. |
| 17 | Update, backup, end | 0:25 | Run `./setup.sh` again: it asks nothing (cut the rebuild). Then show "Backups" in `docs/deployment.md`. | To update later, run the same script again. It keeps your settings and data. On a server the database is backed up every night. Copy the data folder and the settings file yourself. On your own computer, all backups are your job. The full guide is in the repository, in docs. |

## After recording

- Cut the waits (scenes 7, 9, 11, 14 and 17) and add a caption with the real time they took.
- Check that no real password, token or personal email is visible in any frame, including the terminal history and the browser's address bar.
- Delete the VM and the DNS record when you are done.
- Put the video's link in the README "Use it" section next to the guide link.
