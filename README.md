# [`libhal/ci`](https://github.com/libhal/ci) - Continuous Integration

The `libhal/ci` repository provides a collection of GitHub Actions workflows
that are designed to automate the process of building, testing, and deploying
software libraries for various hardware platforms. These workflows are designed
to be used with the libhal library, but can be adapted for use with other
libraries as well.

## Executing Workflows Locally

To test work flows locally on your machine, use the
[`act`](https://nektosact.com/introduction.html) command.

## Workflows

The repository contains the following callable workflows:

### Current Workflows

1. `api_docs_gen.yml`: Generates API documentation using Doxygen and deploys it
   to the API documentation repository. This workflow is triggered on releases.

2. `app_builder2.yml`: Builds applications for a specified platform. Replaces
   the deprecated `app_builder.yml` and `demo_builder.yml` workflows with a
   unified approach using conan-config2.

3. `docs.yml`: Validates public API documentation using Doxygen. Checks that
   all public APIs are properly documented and generates warnings for missing
   documentation.

4. `library_check.yml`: Runs a complete suite of checks on a library including
   tests, linting, and documentation validation. This is the primary CI
   workflow for library development.

5. `lint.yml`: Checks code formatting using clang-format. Validates that code
   follows the libhal style guide for `include/`, `src/`, `demos/`, and
   `tests/` directories. Also runs the `no-continue-infinite-loop` hook (see
   [pre-commit hooks](#pre-commit-hooks)) on every file under `dir`.

6. `package_and_upload.yml`: Creates Conan packages for a specific platform and
   optionally uploads them to a Conan repository. Replaces the deprecated
   `deploy.yml`, `deploy_linux.yml`, and `deploy_mac.yml` workflows.

7. `package_and_upload_all.yml`: Creates Conan packages for all supported
   platforms and architectures that libhal supports. Replaces the deprecated
   `deploy_all.yml` workflow.

8. `semantic_release.yml`: Creates releases from `(minor)` and `(patch)`
   keywords in commit subjects. Releases each major version directory (e.g.
   `v4/` and `v5/`) of a repository independently, including
   `<major>.0.0-alpha.N` pre-releases.

9. `tests.yml`: Runs unit tests for a library on multiple platforms (Linux,
   macOS, and optionally Windows) with optional code coverage reporting.

### macOS on pull requests

Linux jobs always run. macOS runners cost about ten times as much as Linux
runners, so on pull requests the macOS jobs are added only when it matters:

- If the PR description contains `[ci mac]`, that PR runs them.
- If the repository passes `macos_on_pull_requests: true` (an input of
  `library_check.yml`, `tests.yml`, `package_and_upload_all.yml` and
  `package_and_upload.yml`), every PR runs them. Use this for repositories that
  target macOS, such as libhal-mac.

Pushes to main, releases and manual runs always include macOS.

The marker is read when a run starts. After adding it, push a commit to start
a run that includes macOS. Re-running an earlier run uses the description it
started with.

### Internal Workflows

These workflows are used internally by the libhal/ci repository and are not
typically called directly by other repositories:

- `rebase.yml`: Automatically rebases the 5.x.y branch onto main
- `semantic-release.yml`: Releases this repository from `(minor)` and `(patch)`
  in commit subjects, using its own `semantic_release.yml`
- `self_check.yml`: Runs checks on various libhal libraries to ensure workflows
  are functioning correctly
- `take.yml`: Allows contributors to self-assign issues by commenting `.take`

## Usage

To use these workflows in your own repository, you can reference them in your
own GitHub Actions workflows. For example, the `libhal/libhal-stm32f1`
repository uses these workflows in its `ci.yml` workflow.

Here is an example of how to use the `library_check.yml`, `demo_builder.yml`, and `deploy.yml` workflows from the `libhal/ci` repository:

```yaml

name: ✅ CI

on:
  workflow_dispatch:
  pull_request:
  push:
    branches:
      - main
  # Every week re-run these checks to see if changes to the ecosystem have
  # broken this package.
  schedule:
    - cron: "0 12 * * 0"

jobs:
  # Build and run unit tests on the library package
  library_checks:
    uses: libhal/ci/.github/workflows/library_check.yml@5.x.y
    secrets: inherit

  # Check the deploy flow. Without the "version" parameter specified, deploy
  # runs a dry run of the deploy without pushing anything to the server.
  deploy_cortex-m4f_check:
    uses: libhal/ci/.github/workflows/deploy.yml@5.x.y
    with:
      arch: cortex-m4f
      os: baremetal
      compiler: gcc
      compiler_version: 12.3
      compiler_package: arm-gnu-toolchain
    secrets: inherit

  # Build the demo for a specific chip. Because most of the stm32f1
  # architectures are "mostly" the same besides their flash and ram size, if
  # demos build one for chip then it should work for others.
  demo_check:
    uses: libhal/ci/.github/workflows/demo_builder.yml@5.x.y
    with:
      compiler_profile_url: https://github.com/libhal/arm-gnu-toolchain.git
      compiler_profile: v1/arm-gcc-12.3
      platform_profile_url: https://github.com/libhal/libhal-stm32f1.git
      platform_profile: v2/stm32f103c8
    secrets: inherit
```

## Device Libraries

The `libhal/ci` workflows can also be used with device-specific libraries. These
libraries provide implementations of the libhal interfaces for specific devices.

### Example: libhal-esp8266

The `libhal-esp8266` library provides an implementation of the libhal interfaces
for the ESP8266 device. The library uses the `libhal/ci` workflows to automate
building, testing, and deploying the library.

The `ci.yml` workflow for the `libhal-esp8266` library is as follows:

```yaml
name: ✅ CI

on:
  workflow_dispatch:
  pull_request:
  push:
    branches:
      - main
  schedule:
    - cron: "0 12 * * 0"

jobs:
  ci:
    uses: libhal/ci/.github/workflows/library_check.yml@5.x.y
    secrets: inherit

  deploy_cortex-m4f_check:
    uses: libhal/ci/.github/workflows/deploy.yml@5.x.y
    with:
      arch: cortex-m4f
      os: baremetal
      compiler: gcc
      compiler_version: 12.3
      compiler_package: arm-gnu-toolchain
    secrets: inherit

  demo_check:
    uses: libhal/ci/.github/workflows/demo_builder.yml@5.x.y
    with:
      compiler_profile_url: https://github.com/libhal/arm-gnu-toolchain.git
      compiler_profile: v1/arm-gcc-12.3
      platform_profile_url: https://github.com/libhal/libhal-arm-mcu.git
      platform_profile: v1/lpc4078
    secrets: inherit

```

In this workflow:

- The `ci` job uses the `library_check.yml` workflow from `libhal/ci` to build
  and test the `libhal-esp8266` library. Code coverage is enabled for this job.

- The `deploy` job uses the `deploy.yml` workflow from `libhal/ci` to build
  packages for the `libhal-esp8266` library for the `cortex-m4f` processor.
  This simply shows that the package can be built for this specific
  architecture. Because the library doesn't have anything that wouldn't work
  between different cortex-m CPU, only deploying for one architecture should be
  enough.

- The `demo_check` job uses the `demo_builder.yml` workflow from `libhal/ci`
  to build a demo for the `libhal-esp8266` library for the `lpc4078` platform.
  The `processor_profile` and `platform_profile` inputs specify the profiles to
  use for the processor and platform, respectively.

To use the `libhal/ci` workflows with your own device-specific library, you can
follow the same pattern as the `libhal-esp8266` library. Just replace
`libhal-esp8266` with the name of your library, and adjust the
`processor_profile` and `platform_profile` inputs as needed for your device.

> [!IMPORTANT]
> This section is missing the new way we run deployments. Specifically using the
> deploy_all.yml along with a tag number.

## Detailed Workflow Descriptions

### api_docs_gen.yml

Generates and deploys API documentation for libhal libraries.

**Inputs:**

- `dir` (string): Library directory containing `docs/`. Default: "."
- `version` (string): Version/tag to checkout. Default: current branch name
- `repo` (string): GitHub repository to build from. Default: current repository
- `repo_name` (string): Repository name. Default: repository name from GitHub context
- `dry_run` (boolean): Enable dry run mode. Default: false
- `warnings_as_errors` (boolean): Fail on Sphinx warnings before deployment.
  Default: false. Doxygen warning policy is set in the library's `doxygen.conf`.

**Usage:**

```yaml
jobs:
  api_docs:
    uses: libhal/ci/.github/workflows/api_docs_gen.yml@5.x.y
    secrets: inherit
```

### app_builder2.yml

Builds applications/demos for embedded platforms using the new conan-config2 system.

**Inputs:**

- `repo` (string): GitHub repository to build from. Default: current repository
- `version` (string): Version/tag to checkout. Default: "" (uses current branch)
- `conan_version` (string): Conan version to use. Default: "2.16.1"
- `compiler_profile` (string, **required**): Compiler profile path (e.g., "hal/tc/arm-gcc-12.3")
- `platform_profile` (string, **required**): Platform profile path (e.g., "hal/mcu/lpc4078")
- `config2_version` (string): Branch/tag of conan-config2 to use. Default: "main"
- `dir` (string): Directory containing the application. Default: "."
- `library_dir` (string): Directory containing the directory of a library
  needed for the application to build. The library's version will be hard set
  to `latest`. If this input is left empty, then the library build step is
  skipped. Default: "".

**Usage:**

```yaml
jobs:
  build_demo:
    uses: libhal/ci/.github/workflows/app_builder2.yml@5.x.y
    with:
      compiler_profile: hal/tc/arm-gcc-12.3
      platform_profile: hal/mcu/lpc4078
    secrets: inherit
```

### docs.yml

Validates that all public APIs are properly documented using Doxygen.

**Inputs:**

- `library` (string, **required**): Name of the library
- `source_dir` (string, **required**): Source directory to document
- `repo` (string, **required**): GitHub repository location
- `version` (string): Version/tag to checkout. Default: "" (uses current branch)
- `dir` (string, **required**): Directory containing the Conan package

**Usage:**

```yaml
jobs:
  docs:
    uses: libhal/ci/.github/workflows/docs.yml@5.x.y
    with:
      library: libhal-actuator
      source_dir: src
      repo: libhal/libhal-actuator
      dir: .
    secrets: inherit
```

### library_check.yml

Comprehensive CI workflow that runs tests, linting, and documentation checks.

**Inputs:**

- `library` (string): Library name. Default: repository name
- `version` (string): Version/tag to checkout. Default: "" (dry-run, no deployment)
- `coverage` (boolean): Enable code coverage reporting. Default: true
- `fail_on_coverage` (boolean): Fail if coverage threshold not met. Default: false
- `coverage_threshold` (string): Min/max coverage thresholds. Default: "40 80"
- `source_dir` (string): Source code directory. Default: "src"
- `repo` (string): GitHub repository. Default: current repository
- `conan_version` (string): Conan version. Default: "2.22.2"
- `dir` (string): Conan package directory. Default: "."
- `macos_timeout_minutes` (number): Cancel the macOS test job if it runs longer
  than this. Default: 15

**Usage:**

```yaml
jobs:
  ci:
    uses: libhal/ci/.github/workflows/library_check.yml@5.x.y
    with:
      coverage: true
      fail_on_coverage: false
      coverage_threshold: "40 80"
    secrets: inherit
```

### lint.yml

Validates code formatting using clang-format.

**Inputs:**

- `library` (string, **required**): Library name
- `source_dir` (string, **required**): Source directory to lint
- `repo` (string, **required**): GitHub repository
- `version` (string): Version/tag to checkout. Default: ""
- `dir` (string): Package directory. Default: "."

**Usage:**

```yaml
jobs:
  lint:
    uses: libhal/ci/.github/workflows/lint.yml@5.x.y
    with:
      library: libhal-util
      source_dir: src
      repo: libhal/libhal-util
    secrets: inherit
```

### package_and_upload.yml

Creates Conan packages for a specific platform/architecture and uploads to a repository.

**Inputs:**

- `library` (string): Library name. Default: repository name
- `repo` (string): GitHub repository. Default: current repository
- `conan_version` (string): Conan version. Default: "2.18.0"
- `config2_version` (string): conan-config2 branch/tag. Default: "main"
- `version` (string): Package version. Default: "latest" (no upload)
- `runner_os` (string, **required**): GitHub runner OS (e.g., "ubuntu-24.04", "macos-15")
- `arch` (string, **required**): Target architecture (e.g., "x86_64", "cortex-m4f")
- `os` (string, **required**): Target OS (e.g., "Linux", "baremetal")
- `compiler_profile` (string, **required**): Compiler profile path
- `dir` (string): Conan package directory. Default: "."
- `remote_url` (string): Conan repository URL. Default: ""
- `extra_conan_arguments` (string): Extra arguments for `conan create`.
  Default: ""
- `build_types` (string): Comma separated build types to create. Default:
  "Debug,MinSizeRel,Release"
- `timeout_minutes` (number): Cancel the job if it runs longer than this.
  Default: 30

**Secrets:**

- `conan_remote_user`: Username for Conan repository
- `conan_remote_password`: Password for Conan repository

**Usage:**

```yaml
jobs:
  deploy:
    uses: libhal/ci/.github/workflows/package_and_upload.yml@5.x.y
    with:
      runner_os: ubuntu-24.04
      arch: cortex-m4f
      os: baremetal
      compiler_profile: hal/tc/arm-gcc
      version: "1.0.0"
      remote_url: https://example.jfrog.io/artifactory/api/conan/my-repo
    secrets:
      conan_remote_user: ${{ secrets.CONAN_USER }}
      conan_remote_password: ${{ secrets.CONAN_PASSWORD }}
```

### package_and_upload_all.yml

Creates Conan packages for the platforms and architectures libhal supports.

**Inputs:**

- `library` (string): Library name. Default: repository name
- `repo` (string): GitHub repository. Default: current repository
- `version` (string): Package version. Default: "latest" (no upload)
- `conan_version` (string): Conan version. Default: "2.22.2"
- `dir` (string): Conan package directory. Default: "."
- `remote_url` (string): Conan repository URL. Default: ""
- `modules_support_needed` (boolean): The package uses C++20 modules, so the
  GCC Cortex-M job is skipped. Default: `false`
- `coroutine_support_needed` (boolean): The package uses coroutines, so
  ARMv6-M (Cortex-M0, M0+, M1) is skipped. Default: `false`
- `llvm_profile` (string): Compiler profile for the LLVM builds, e.g.
  "hal/tc/llvm-23". Default: "hal/tc/llvm"
- `macos_timeout_minutes` (number): Cancel the macOS job if it runs longer than
  this. Default: 15
- `extra_conan_arguments` (string): Extra arguments for `conan create`.
  Default: ""
- `ci_ref` (string): Git ref of libhal/ci to take scripts from. Default:
  "5.x.y"

**Secrets:**

- `conan_remote_user`: Username for Conan repository
- `conan_remote_password`: Password for Conan repository

It runs in one of two modes, picked by `version`:

| | Check (`version: latest`, nothing uploaded) | Deploy (`version` set) |
| --- | --- | --- |
| Build types | `MinSizeRel` | `Debug`, `MinSizeRel`, `Release` |
| Linux x86_64, Linux armv8, macOS armv8 (LLVM) | ✅ | ✅ |
| Cortex-M (LLVM) | M0+, M3, M4F, M33F in one job | M0, M0+, M1, M3, M4, M4F, M7F, M7D, M23, M33, M33F, M35PF, M55, M85, split evenly across three jobs |
| Cortex-M (GCC, when `modules_support_needed` is false) | M0+, M3, M4F, M33F | every Cortex-M architecture |

Check mode keeps pull requests and pushes to main cheap. Deploys still build
everything they upload. A first "📋 Plan" job makes these choices in one
place and the build jobs read its outputs. ARMv6-M (M0, M0+, M1) is left out of both when
`coroutine_support_needed` is true.

Host jobs time out after 30 minutes and Cortex-M jobs after 45, so a hung
runner can't run for hours.

Within each Cortex-M job, only the first package runs its `test_package`. A
test_package rebuilds every imported C++ module (mp-units, libhal, ...) just to
link one program, so running it for every architecture and build type roughly
doubled the job's time.

**Usage:**

```yaml
jobs:
  deploy_all:
    uses: libhal/ci/.github/workflows/package_and_upload_all.yml@5.x.y
    with:
      version: "1.0.0"
      remote_url: https://example.jfrog.io/artifactory/api/conan/my-repo
    secrets:
      conan_remote_user: ${{ secrets.CONAN_USER }}
      conan_remote_password: ${{ secrets.CONAN_PASSWORD }}
```

### semantic_release.yml

Creates GitHub releases from keywords in commit subjects. A repository can
hold several major versions side by side, each in its own directory (a
"version line", e.g. `v4/` and `v5/`), and each line is released
independently. The version logic is in
[`.github/scripts/semantic_release.py`](.github/scripts/semantic_release.py).

**Rules:**

- A line only sees its own tags (`<major>.*`) and only counts commits that
  change its directory since its last release. A commit that changes several
  directories counts for each of their lines.
- `(minor)` or `(patch)` in a commit **subject** asks for a release. Commit
  bodies are ignored, so a squash merge's list of commits doesn't count.
- The highest keyword since the last release wins: `(minor)` makes
  `<major>.X+1.0`, `(patch)` makes `<major>.X.Y+1`. Several `(patch)` commits
  make one patch release.
- `(major)` fails the run. Major versions are started by hand: publish the
  line's first tag (`<major>.0.0-alpha.1` or `<major>.0.0`) yourself and add
  the line to `lines`.
- A line whose only tags are `<major>.0.0-alpha.K` makes pre-releases: either
  keyword cuts `<major>.0.0-alpha.K+1`. Publishing `<major>.0.0` by hand
  switches the line to normal releases.
- Releases are computed from the last tag, not from the commits in one push,
  so a skipped or failed run is picked up by the next push.

**Inputs:**

- `lines` (string, **required**): JSON list of version lines, each
  `{"major": <number>, "dir": <path>}`. A single-directory repository uses one
  line with `"dir": "."`.
- `dry_run` (boolean): Print the releases that would be created instead of
  creating them. Default: `false`
- `ci_ref` (string): Git ref of libhal/ci to take the script from. Default:
  "5.x.y"

**Secrets:**

- `release_token`: Personal access token used to create the releases.
  Required unless `dry_run` is true. A release created with the workflow's own
  `GITHUB_TOKEN` doesn't trigger the repository's deploy workflow.

**Usage:**

```yaml
name: 🏷️ Semantic Release

on:
  push:
    branches:
      - main

# Keeps two pushes from computing the same version
concurrency:
  group: semantic-release
  cancel-in-progress: false

jobs:
  release:
    uses: libhal/ci/.github/workflows/semantic_release.yml@5.x.y
    with:
      lines: '[{"major": 4, "dir": "v4"}, {"major": 5, "dir": "v5"}]'
    secrets:
      release_token: ${{ secrets.SEMANTIC_RELEASE }}
```

**Testing the script locally:**

```bash
# Unit tests (build throwaway git repositories, no network)
python3 -m unittest discover -s .github/scripts -p "test_*.py"

# What would be released for a line of a local clone
cd path/to/libhal
python3 path/to/ci/.github/scripts/semantic_release.py --major 4 --dir v4
```

### tests.yml

Runs unit tests on multiple platforms.

**Inputs:**

- `repo` (string): GitHub repository to build from. Default: current repository
- `version` (string): Version/tag to checkout. Default: "" (uses current branch)
- `dir` (string): Directory containing the Conan package. Default: "."
- `conan_version` (string): Conan version. Default: "2.22.2"
- `config2_version` (string): conan-config2 branch/tag. Default: "main"
- `macos_timeout_minutes` (number): Cancel the macOS job if it runs longer than
  this. Default: 15

**Deprecated Inputs (no longer used):**

- `library` (string): No longer needed, repo name is auto-detected
- `llvm` (string): LLVM version now comes from llvm-toolchain package in llvm profile
- `coverage` (boolean): Coverage should be handled by the package itself
- `fail_on_coverage` (boolean): Coverage should be handled by the package itself
- `coverage_threshold` (string): Coverage should be handled by the package itself

Runs tests on:

- Ubuntu 24.04 (x86_64, Linux)
- macOS 15 (armv8, macOS), on pull requests only with `[ci mac]` in the
  description or `macos_on_pull_requests: true`

The Ubuntu job times out after 30 minutes and the macOS job after
`macos_timeout_minutes`.

**Usage:**

```yaml
jobs:
  tests:
    uses: libhal/ci/.github/workflows/tests.yml@5.x.y
    secrets: inherit
```

Or with custom options:

```yaml
jobs:
  tests:
    uses: libhal/ci/.github/workflows/tests.yml@5.x.y
    with:
      repo: libhal/libhal-util
      conan_version: "2.22.2"
    secrets: inherit
```

## pre-commit hooks

`.pre-commit-hooks.yaml` defines hooks that any repository can run with
[pre-commit](https://pre-commit.com):

```yaml
repos:
  - repo: https://github.com/libhal/ci
    rev: 5.9.0 # a release tag of this repository
    hooks:
      - id: no-continue-infinite-loop
```

- `no-continue-infinite-loop`: rejects an infinite loop whose body is only
  `continue;`, such as `while (true) { continue; }`. The compiler may assume
  that a loop without side effects ends, so Clang deletes it, and execution
  falls into whatever code follows. Leave the body empty, with a comment inside
  saying why (libhal style guide, S.3.7). `lint.yml` runs this hook too.

## Deprecated Workflows

The following workflows are deprecated and should not be used in new projects. They are maintained for backwards compatibility but will be removed in a future release.

### app_builder.yml (DEPRECATED)

**Status:** Deprecated - Use `app_builder2.yml` instead

This workflow has been replaced by `app_builder2.yml` which uses the new conan-config2 system for a more streamlined configuration approach.

### demo_builder.yml (DEPRECATED)

**Status:** Deprecated - Use `app_builder2.yml` instead

This workflow has been replaced by `app_builder2.yml`. The new workflow handles both applications and demos with a unified approach.

### deploy.yml (DEPRECATED)

**Status:** Deprecated - Use `package_and_upload.yml` instead

This workflow has been replaced by `package_and_upload.yml` which provides better configuration options and supports custom Conan repositories.

### deploy_all.yml (DEPRECATED)

**Status:** Deprecated - Use `package_and_upload_all.yml` instead

This workflow has been replaced by `package_and_upload_all.yml` which includes updated architecture support and uses the new conan-config2 system.

### deploy_linux.yml (DEPRECATED)

**Status:** Deprecated - Use `package_and_upload.yml` instead

This workflow has been replaced by `package_and_upload.yml` with `runner_os: ubuntu-24.04` specified.

### deploy_mac.yml (DEPRECATED)

**Status:** Deprecated - Use `package_and_upload.yml` instead

This workflow has been replaced by `package_and_upload.yml` with `runner_os: macos-latest` specified.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for details.

## License

Apache 2.0; see [`LICENSE`](LICENSE) for details.
