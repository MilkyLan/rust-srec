# Douyin CDN fallback image

See the [upstream adaptation guide (中文)](UPSTREAM.md) for the full change list, compatibility checks, and patch regeneration steps.

The [GitHub Actions workflow](../../.github/workflows/cdn-fallback.yml) follows stable `rust-srec-vX.Y.Z` releases from `hua0512/rust-srec`. The recorder and web frontend images use the same upstream release tag and target `linux/amd64`. Both images carry `X.Y.Z-cdn-fallback` and `latest` tags. The upstream `main` branch and `dev` image may include changes made after that tag, even when the program reports the same version number.

The scheduled workflow checks once a day and skips publishing when both `latest` tags already match the current versioned images. It also runs on manual dispatch and on pushes to the fork's `main` branch that touch the workflow or files in this directory.

## Local build

Run `bash scripts/cdn-fallback/apply.sh /path/to/clean/upstream` from the maintenance repository. This stages the numbered patches and copies the translation overlay into the frontend build context. In the upstream checkout, run `docker build rust-srec/frontend` or run `pnpm install --frozen-lockfile` and `sh cdn-fallback/build.sh` inside `rust-srec/frontend`. The build generates both language catalogs and the route tree.

For a native Linux backend build, run `sh rust-srec/scripts/cargo-parallel.sh build --locked --release --features tls-native-fallback -p rust-srec --bin rust-srec` in the patched upstream checkout. This uses ThinLTO and detects the available CPUs at build time. Both Docker build stages use the same launcher.

## Recording behavior

If a live Douyin room has no eligible stream outside the CDN blacklist, the recorder waits 10 seconds and fetches the streams again, up to five times. An eligible stream outside the blacklist ends retries immediately. After the fifth retry, the recorder can use an eligible blacklisted stream from that response. The preferred quality affects the ranking of available streams. Going offline ends the retries. Both the built-in extractor and Streamlink use this selection rule. Other platforms continue to enforce the blacklist strictly.

For Douyin, the CDN blacklist and preferences compare against the stream hostname, ignoring case. For example, the plain entries `26.` and `26-admin.` match substrings of `pull-flv-f26.douyinliving.com` and `pull-flv-f26-admin.douyinliving.com`, respectively.

Blacklist entries containing `*` match the entire value, with each `*` standing for zero or more characters. For example, `*26*` matches any hostname containing `26`, and `pull-*.douyinliving.com` matches hostnames with that prefix and suffix. Other characters are matched literally. For platforms other than Douyin, the value is the stream's CDN field when present and the full stream URL otherwise.

## Session CDN hosts

Each recording session keeps a list of the CDN hostnames seen across its live checks, including candidates excluded by stream selection. Select **CDN** in the top-right corner of the card to open the list in a popover. Results from Douyin retries carry the retry number, for example `try1：pull-flv-q13.douyincdn.com`. The same hostname can appear under more than one retry number. Sessions completed before this feature was installed show an empty list.

## ASS burn-in

The built-in x264 preset uses the first video stream's reported bitrate, with a default target ceiling of 21,000 kbps. If ffprobe cannot read the bitrate, the job logs a warning and uses the ceiling. The ceiling limits the target average bitrate. Short peaks can exceed it. Both source and fixed bitrate modes omit the automatic CRF option.

On first startup, the recorder updates the built-in x264 preset if it has no saved rate control mode or explicit bitrate. It selects 13 encoder threads, the superfast preset, MP4 output with an empty suffix, and passthrough of the original video and subtitles. It keeps the font directory and respects later edits. For example, `clip.flv` produces `clip.mp4`. If the output would have the same name as its input, the recorder adds `_burnin` to protect the source.

## Command preset concurrency

The **Run command** preset editor shows which concurrency limit applies. Choose **Upload** to share the upload limit with built-in upload tools, or **File Operations** or **Cleanup** to share the I/O limit. All other categories, uncategorized commands and inline commands use the CPU limit. Built-in processors keep their own limits.

A workflow records the selected pool when the run is created. Changing a preset affects future runs. Retries and restarts keep the original assignment, including the CPU assignment for commands queued before this update.

## Install with Docker Compose

Back up the database and Compose file before replacing an existing recorder. If the current recorder uses a development image, check the database compatibility described below first. Set both services' `image` values to the published fallback tag for the desired release. The Compose setting below targets upstream [`v0.9.1`](https://github.com/hua0512/rust-srec/releases/tag/rust-srec-v0.9.1) and can be used once both images have been published.

```yaml
services:
  rust-srec:
    image: ghcr.io/milkylan/rust-srec:0.9.1-cdn-fallback
  frontend:
    image: ghcr.io/milkylan/rust-srec-frontend:0.9.1-cdn-fallback
```

Use `latest` on both services to follow the newest published pair when you pull updates. Keep both versioned tags if you want to stay on a specific release. Keep the environment settings and use a database volume compatible with the target image. From the Compose project directory, pull the images, recreate both services, and check their status.

```sh
docker compose pull rust-srec frontend
docker compose up -d rust-srec frontend
docker compose ps rust-srec frontend
```

Check the liveness endpoint from inside the backend container. The response should include `"status":"alive"`.

```sh
docker compose exec -T rust-srec sh -c \
  'curl -fsS "http://127.0.0.1:${API_PORT:-12555}/api/health/live"'
```

## Database compatibility

The `0.9.1-cdn-fallback` recorder accepts new databases and databases from upstream `v0.9.0` or `v0.9.1` and earlier CDN fallback images. On upgrade it moves saved CDN hostnames into a dedicated table and removes the old fork migration entry after matching its checksum. The upstream notification proxy migration can then run under its own version number. Back up the existing database before starting the new recorder so you can restore it if you need to roll back.

### Switching from a development image

At startup, SQLx reads the database's `_sqlx_migrations` table and compares the recorded migration versions with the migrations embedded in the recorder. A migration recorded in the database and absent from the image stops startup with an error such as `migration 20261108120000 was previously applied but is missing in the resolved migrations`. An image that includes the same applied migrations can pass this check.

Migration [`20261108120000`](https://github.com/hua0512/rust-srec/blob/rust-srec-v0.9.0/rust-srec/migrations/20261108120000_disable_cancelled_streamers.sql) first shipped in `v0.9.0`. It converts `CANCELLED` streamers to `DISABLED` and clears their error and retry state. The migration updates rows without changing the schema.

The `0.9.1-cdn-fallback` image includes this migration. Development images can include migrations after the stable release, so compare the applied versions with those in the release before switching.

## Build and publish

The workflow checks the release tag against the Cargo version and runs focused tests alongside both image builds. The publish job updates tags only after all three jobs pass. If a new release changes the patched code and the patch no longer applies, the workflow stops. Update the affected patch against that upstream release and push the change to retry.
