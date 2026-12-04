# DevBoard — Jenkins CI/CD Pipeline

This guide explains the Jenkins pipeline in `Jenkinsfile`. It covers what each stage does, what Jenkins needs before the job can run, where the security reports go, and how to roll back to an earlier image. For running the app itself, see the main README.

In every run, the pipeline:

- lints, scans and tests the **frontend** (React + Vite) and the **backend** (Go)
- builds both Docker images, tags them with the **commit SHA** and `latest`, and pushes them to Docker Hub
- saves every scan report to `reports/` and to the build page, and zips the previous build's reports when a new build starts

---

## Pipeline stages

| # | Stage | What it does |
| - | ----- | ------------ |
| 1 | Archive Previous Reports | Zips the reports left by the previous build into `reports/archive/`, then empties `reports/` |
| 2 | Checkout | Clones the `main` branch, saves the short commit SHA as `GIT_SHA` and shows it as the build description (`Commit: <sha>`) |
| 3 | Verify Toolchain | Prints the Go, Node.js and npm versions |
| 4 | Lint & Static Checks | Frontend: `npm ci` and `npm run lint` (ESLint). Backend: fails if any Go file isn't `gofmt`-formatted, then runs `go vet ./...` |
| 5 | Secret Scan | Gitleaks v8.30.1 scans the git history for secrets. Secret values are redacted in the report |
| 6 | Dependency Scan | `npm audit` for the frontend, govulncheck v1.10.0 for the backend |
| 7 | Build & Scan Images | For each app: Hadolint checks the Dockerfile, `docker build` tags the image `:<sha>` and `:latest`, and Trivy scans the `:<sha>` image for HIGH and CRITICAL vulnerabilities that have a fix |
| 8 | SonarQube Analysis | Runs the SonarQube scanner in a Docker container on `backend` and `frontend`, then waits for the Quality Gate result |
| 9 | SonarQube Report | `scripts/generate_sonar_report.py` turns the SonarQube results into an HTML report: Quality Gate status, metrics and up to 100 open issues |
| 10 | Unit Tests | `npm run test` (Vitest) and `go test ./...` |
| 11 | Push to Docker Hub | Pushes `:<sha>` and `:latest` for both images, only if the build result is still `SUCCESS` |
| — | After every build | Logs out of Docker Hub and `dhi.io`, whether the build passed or failed |

### What stops a build

| Check | When it finds a problem |
| ----- | ----------------------- |
| ESLint, gofmt, `go vet` | Build **fails** |
| Gitleaks (secret found) | Build **fails** |
| govulncheck (vulnerability found) | Build **fails** |
| Unit tests | Build **fails** |
| A tool that errors out (Docker build, a scanner, the report script) | Build **fails** |
| SonarQube scan or Quality Gate | Build marked **UNSTABLE** |
| npm audit, Hadolint, Trivy findings | **Report only**: the build continues |

When a stage fails, Jenkins skips every stage after it. **Push to Docker Hub** also checks that the build result is still `SUCCESS`, so an UNSTABLE build is not pushed either. Findings from npm audit, Hadolint and Trivy never stop the push, so read those reports.

---

## Reports

| File | Tool | Stage |
| ---- | ---- | ----- |
| `gitleaks-report.json` | Gitleaks (JSON, secrets redacted) | Secret Scan |
| `npm_report.json` | npm audit (JSON) | Dependency Scan |
| `govulncheck-report.txt` | govulncheck | Dependency Scan |
| `hadolint-report_frontend.txt`, `hadolint-report_backend.txt` | Hadolint | Build & Scan Images |
| `trivy-report_frontend.txt`, `trivy-report_backend.txt` | Trivy (HIGH and CRITICAL) | Build & Scan Images |
| `sonarqube-report.html` | SonarQube summary | SonarQube Report |

**Where to find them**

- **On the build page**, under *Build Artifacts*. Each stage saves its reports when it finishes, even when the stage fails.
- **In the workspace**, in `reports/`. This folder always holds the reports of the latest build.
- **For older builds**, in `reports/archive/`. When a new build starts, the files in `reports/` are zipped into `reports_YYYY-MM-DD_HH-MM-SS.zip` and then deleted. The zip is named after the time the previous build wrote its last report, in the agent's time zone.

```
<job workspace>/
├── Jenkinsfile
├── sonar-project.properties
├── scripts/generate_sonar_report.py
├── frontend/          React + Vite app and its Dockerfile
├── backend/           Go API and its Dockerfile
└── reports/           reports of the latest build
    └── archive/       one zip per earlier build
```

---

## Docker images and rollback

The pipeline pushes two images to the Docker Hub account stored in the `dockerHubCreds` credential:

- `<dockerhub-user>/devboard-frontend`
- `<dockerhub-user>/devboard-backend`

Each image gets two tags:

| Tag | Meaning |
| --- | ------- |
| `:<sha>`, e.g. `:1a2b3c4` | The image built from that commit |
| `:latest` | The image from the most recent successful build |

Each build's description in Jenkins shows its commit (`Commit: 1a2b3c4`), so the build history tells you which tag each build pushed. Only successful (green) builds push images.

### Rolling back

1. In the job's build history, find the last good green build and note the SHA in its description.
2. Deploy that tag. For example, set the backend image in your deployment to `<dockerhub-user>/devboard-backend:<sha>`, and do the same for the frontend.
3. If your deployment always pulls `:latest`, point `latest` back at that build:

   ```bash
   docker pull <dockerhub-user>/devboard-backend:<sha>
   docker tag  <dockerhub-user>/devboard-backend:<sha> <dockerhub-user>/devboard-backend:latest
   docker push <dockerhub-user>/devboard-backend:latest
   ```

   Repeat for `devboard-frontend`. The next successful build moves `latest` forward again.

---

## Setting up Jenkins

### 1. Plugins

Install these from **Manage Jenkins → Plugins**. The first three come with Jenkins' suggested plugins.

| Plugin | Why it's needed |
| ------ | --------------- |
| Pipeline | Runs the declarative `Jenkinsfile` |
| Git | The `git` checkout step |
| Credentials Binding | `withCredentials` for Docker Hub and SonarQube |
| Go | The `go` tool in the `tools` block |
| NodeJS | The `nodejs` tool in the `tools` block |

No Docker or SonarQube plugin is needed. The pipeline calls the `docker` command directly and runs the SonarQube scanner as a container.

### 2. Tools

Add these in **Manage Jenkins → Tools**. The names must match the `tools` block exactly.

| Type | Name | Version |
| ---- | ---- | ------- |
| Go | `go-1.26.11` | Go 1.26.11. `backend/go.mod` and govulncheck v1.10.0 both need Go 1.26 or newer |
| NodeJS | `node-24` | Node.js 24 |

### 3. Credentials

Add these in **Manage Jenkins → Credentials → System → Global credentials**:

| ID | Kind | Value |
| -- | ---- | ----- |
| `dockerHubCreds` | Username with password | Docker Hub username and password or access token. Also used to log in to `dhi.io`, which hosts the frontend's nginx base image |
| `sonar-token` | Secret text | A SonarQube token. Create one in SonarQube under **My Account → Security → Generate Tokens** |

### 4. Build agent

The job runs on any agent (`agent any`). That machine needs:

- Linux with `git` and `python3` (the report script only uses the standard library)
- Docker, with the Jenkins user allowed to run it, for example by being in the `docker` group
- Trivy on the `PATH`
- Network access to GitHub, Docker Hub, `dhi.io`, the Go module proxy, the npm registry and your SonarQube server

The pipeline installs Gitleaks and govulncheck itself with `go install`. Hadolint and the SonarQube scanner run as Docker containers, so you don't install them either.

### 5. SonarQube

- To set up the server, see *How to Install and Set Up SonarQube on EC2* in the main README.
- Project settings come from `sonar-project.properties`: project key `tws-devboard`, sources `backend,frontend`.
- The server URL is set as `SONAR_HOST_URL` in two stages, **SonarQube Analysis** and **SonarQube Report**. If the server moves, change both.
- The scanner waits for the Quality Gate itself (`sonar.qualitygate.wait=true`), so you don't need a webhook.

### 6. Create the job

1. Click **New Item**, enter a name, choose **Pipeline** and click **OK**.
2. In the **Pipeline** section, choose one of these:
   - **Pipeline script from SCM**: Git, repository `https://github.com/ShubhamK0816/tws-devboard.git`, branch `*/main`, script path `Jenkinsfile`
   - **Pipeline script**: paste the contents of `Jenkinsfile`
3. Click **Save**, then **Build Now**.

The first build is slower: it has no reports to archive yet, and it compiles Gitleaks and govulncheck. Later builds reuse the Go and npm caches kept in the workspace's `@tmp` folder.

---

## Configuration reference

| Variable | Value | Used for |
| -------- | ----- | -------- |
| `GOPATH` | `${WORKSPACE_TMP}/go` | Go modules, plus the installed Gitleaks and govulncheck |
| `GOCACHE` | `${WORKSPACE_TMP}/go-cache` | Go build cache |
| `npm_config_cache` | `${WORKSPACE_TMP}/npm-cache` | npm download cache |
| `REPORT_DIR` | `${WORKSPACE}/reports` | The folder every report is written to |
| `GIT_SHA` | Set in **Checkout** | Short commit SHA, used as the image tag |

| Tool | Version | Pinned in stage |
| ---- | ------- | --------------- |
| Gitleaks | v8.30.1 | Secret Scan |
| govulncheck | v1.10.0 | Dependency Scan |
| Hadolint | v2.14.0 (Docker image) | Build & Scan Images |
| Trivy | Whatever is installed on the agent | Not pinned |
| SonarQube scanner | `sonarsource/sonar-scanner-cli` (latest image) | Not pinned |

When you upgrade Go, change the Go tool in Jenkins, the name in the `tools` block and the govulncheck version at the same time.

---

## Housekeeping

These grow with every build, so clear out old ones from time to time:

- the zips in `reports/archive/` (one per build)
- the SHA-tagged images on the agent (one set per build)
- the build artifacts Jenkins keeps for every build. You can limit these with **Discard old builds** in the job settings.

---

## Troubleshooting

| Problem | Cause and fix |
| ------- | ------------- |
| **Lint & Static Checks** fails at `test -z ...` | Some Go files aren't formatted. The log line `+ test -z <files>` names them. Run `gofmt -w .` in `backend/` and commit |
| **Push to Docker Hub** is skipped | An earlier stage failed (the log says `Stage "Push to Docker Hub" skipped due to earlier failure(s)`), or the build is UNSTABLE because the SonarQube scan or Quality Gate failed |
| `permission denied` on `/var/run/docker.sock` | The Jenkins user can't use Docker. Add it to the `docker` group and restart Jenkins |
| `trivy: command not found` | Trivy isn't installed on the agent |
| **SonarQube Report** fails with `SonarQube API request failed` | The SonarQube server can't be reached, or `sonar-token` is wrong |