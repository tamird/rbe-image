"""Merges tar archives into the root file system of the image."""

def _rootfs_impl(ctx):
    bsdtar = ctx.toolchains["@tar.bzl//tar/toolchain:type"]
    out = ctx.actions.declare_file(ctx.attr.name + ".tar")

    args = ctx.actions.args()
    args.add("--create")
    args.add("--file", out)

    # The entries keep the metadata that they have in srcs, so the output
    # holds nothing from the build machine.
    args.add_all(ctx.attr.includes, before_each = "--include")
    args.add_all(ctx.attr.excludes, before_each = "--exclude")
    args.add_all(ctx.files.srcs, format_each = "@%s")

    ctx.actions.run(
        executable = bsdtar.tarinfo.binary,
        arguments = [args],
        inputs = ctx.files.srcs,
        outputs = [out],
        tools = bsdtar.default.files,
        mnemonic = "Rootfs",
        progress_message = "Merging root file system %{label}",
    )
    return [DefaultInfo(files = depset([out]))]

rootfs = rule(
    implementation = _rootfs_impl,
    doc = """Merges tar archives, in order, into one uncompressed tar archive.

When two archives have an entry for the same path, both entries go into the
output, in the order of srcs. A runtime that unpacks the archive keeps the
last one.
""",
    attrs = {
        "excludes": attr.string_list(
            doc = "bsdtar --exclude patterns for entries to leave out.",
        ),
        "includes": attr.string_list(
            doc = "bsdtar --include patterns. If set, only matching entries go in.",
        ),
        "srcs": attr.label_list(
            allow_files = [".tar", ".tar.gz", ".tar.xz", ".tar.zst"],
            doc = "The archives to merge.",
            mandatory = True,
        ),
    },
    toolchains = ["@tar.bzl//tar/toolchain:type"],
)

def debian_files(name, package, files, copyright = None, **kwargs):
    """Takes only the listed files from a Debian package.

    Args:
      name: the target name.
      package: the Debian package, as apt.install in MODULE.bazel names it.
      files: bsdtar patterns for the files to take, such as "./usr/bin/ls".
        A pattern that names a directory takes all of it.
      copyright: the path of the package's copyright file, which the image
        keeps because the licenses of the packages ask that copies carry
        it. Defaults to the path in the package's own documentation
        directory.
      **kwargs: passed to rootfs.
    """
    rootfs(
        name = name,
        srcs = ["@trixie//%s:data" % package],
        includes = files + [copyright or "./usr/share/doc/%s/copyright" % package],
        **kwargs,
    )
