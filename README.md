# rbe-image

A minimal container image for Bazel remote execution (RBE) on Linux, built
with Bazel from nothing (`FROM scratch`). It has only what remote actions
need: it takes from Debian packages only the files that actions run, and the
files that those need. Each file is there because an action needs it, so each
one also records a place where builds are not hermetic.
[`image/BUILD.bazel`](image/BUILD.bazel) lists each file in the image and why,
and what is left out and why.

The image is multi-architecture (linux/amd64 and linux/arm64) and
reproducible: the same commit gives the same image digest. The Debian packages
come from a fixed snapshot of the Debian archive (see `MODULE.bazel`), and
`MODULE.bazel.lock` pins the package indices.

## Build, test and push

Bazel runs on BuildBuddy (see `.bazelrc`):

```sh
bazel test --config=remote //...
bazel run --config=remote --config=push //image:push
```

`bazel test //...` builds the image and tests it on an executor of each
architecture: each ELF file in the image must find its dynamic loader and
shared libraries in the image, and each program in `/usr/bin` must run with
the loader of the image.

`buildbuddy.yaml` runs `bazel test //...` on each push and pull request,
and `.github/workflows/push.yml` pushes the image on each push to `main`. It
tags the image `latest` and with the commit, so that each pushed digest stays
tagged, and it records a signed build provenance attestation for the digest.

## Add a file

Add the file to the `debian_files` target of its package in
`image/BUILD.bazel`, with the reason that actions need it. If the package
is new, also add it to `apt.install` in `MODULE.bazel` and update the
lockfile as in "Updating".

## Updating

The maintainers of this repository update the image once a month, when
Dependabot opens its monthly pull request for the GitHub Actions. Dependabot
cannot update the Debian packages or the Bazel modules (see
`.github/dependabot.yml`), so the maintainers do these by hand:

1. Change the Debian snapshot timestamp in `MODULE.bazel` to a recent one,
   and update the `bazel_dep` versions and `.bazelversion`.
2. Run `bazel build --nobuild --lockfile_mode=update //...` and commit
   `MODULE.bazel.lock`.
3. Run `bazel test --config=remote //...`, and merge. The push workflow
   prints the new digest.
4. In each project that pins the image, such as gVisor
   (`_CONTAINER_IMAGE` in `tools/bazeldefs/exec.bzl`), change the digest and
   run its CI.

To verify an image, build it from the commit that its tag names and compare
the digests: the build is reproducible, so
`bazel build --output_groups=+digest //image:index` on any machine writes the
same digest to `bazel-bin/image/index_digest`. The attestation of the push
workflow also names the commit:

```sh
gh attestation verify oci://ghcr.io/tamird/rbe-image@DIGEST --repo tamird/rbe-image
```

The image has the copyright file of each Debian package that it takes files
from, at `/usr/share/doc/PACKAGE/copyright`: the `debian_files` macro in
`image/rootfs.bzl` adds it to the files of the package.
