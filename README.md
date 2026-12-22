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
bazel run --config=remote //image:push
```

`bazel test //...` builds the image and tests it on an executor of each
architecture: each ELF file in the image must find its dynamic loader and
shared libraries in the image, and each program in `/usr/bin` must run with
the loader of the image.

`buildbuddy.yaml` runs `bazel test //...` on each push and pull request,
and `.github/workflows/push.yml` pushes the image on each push to `main`.

## Add a file

Add the file to the `debian_files` target of its package in
`image/BUILD.bazel`, with the reason that actions need it. If the package
is new, also add it to `apt.install` in `MODULE.bazel` and update the
lockfile as below.

## Update the packages

1. Change the snapshot timestamp in `MODULE.bazel`.
2. Run `bazel build --nobuild --lockfile_mode=update //...` and commit
   `MODULE.bazel.lock`.
3. Run `bazel test --config=remote //...`.
