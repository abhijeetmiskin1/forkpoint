"""Record the dependency inventory and optionally save the exact offline image."""

import argparse
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
import subprocess


def invoke(*arguments):
    return subprocess.check_output(arguments, text=True).strip()


def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def freeze(image, kit, policy_files, *, archive=None):
    details, = json.loads(invoke("docker", "image", "inspect", image))
    platform = f'{details["Os"]}/{details["Architecture"]}'
    packages = invoke(
        "docker", "run", "--rm", "--network", "none", "--pull", "never",
        "--platform", platform, "--entrypoint", "dpkg-query", image,
        "-W", "-f=${Package}\t${Version}\n",
    ).splitlines()
    package_inventory = "\n".join(sorted(packages)) + "\n"
    runtime = json.loads(invoke(
        "docker", "run", "--rm", "--network", "none", "--pull", "never",
        "--platform", platform, "--entrypoint", "python", image, "-c",
        "import json, platform; from forkpoint import Forkpoint; "
        "print(json.dumps({'python': platform.python_version(), 'policy': Forkpoint().question_policy}))",
    ))
    image_sources = json.loads(invoke(
        "docker", "run", "--rm", "--network", "none", "--pull", "never",
        "--platform", platform, "--entrypoint", "python", image, "-c",
        "import hashlib,json,pathlib; print(json.dumps({str(p.relative_to('/app')): "
        "hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path('/app/forkpoint').glob('*.py')}))",
    ))
    checkout_sources = {str(path): digest(path) for path in sorted(Path("forkpoint").glob("*.py"))}
    if image_sources != checkout_sources:
        raise ValueError("Installed Forkpoint source differs from the checkout")
    for path, expected in checkout_sources.items():
        committed = subprocess.check_output(["git", "show", f"HEAD:{path}"])
        if sha256(committed).hexdigest() != expected:
            raise ValueError(f"Installed Forkpoint source differs from the commit: {path}")
    result = {
        "source_revision": invoke("git", "rev-parse", "HEAD"),
        "image_tag": image,
        "image_id": details["Id"],
        "platform": platform,
        "daemon": invoke("docker", "info", "--format", "{{.OSType}}/{{.Architecture}} {{.ServerVersion}}"),
        "entrypoint": details["Config"]["Entrypoint"],
        "image_user": details["Config"]["User"],
        "runtime": runtime,
        "dpkg_packages": sorted(packages),
        "dpkg_packages_sha256": sha256(package_inventory.encode()).hexdigest(),
        "verified_image_source_digests": checkout_sources,
        "policy_source_digests": {str(path): digest(path) for path in policy_files},
        "starter_archive_sha256": digest(kit),
        "rejected_local_model": "disabled",
        "untrusted_source_execution": "disabled",
    }
    if archive:
        with archive.open("xb") as target, gzip.GzipFile(fileobj=target, filename="", mode="wb", mtime=0) as compressed:
            with subprocess.Popen(["docker", "image", "save", image], stdout=subprocess.PIPE) as process:
                shutil.copyfileobj(process.stdout, compressed)
                if process.wait():
                    raise RuntimeError("docker image save failed")
        result["archive"] = {"filename": archive.name, "sha256": digest(archive),
                             "bytes": archive.stat().st_size}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--kit-zip", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    policy = [Path(name) for name in ("Dockerfile", "forkpoint/interview.py", "forkpoint/claims.py")]
    if Path("forkpoint/strategy.py").is_file():
        policy.append(Path("forkpoint/strategy.py"))
    report = freeze(args.image, args.kit_zip, policy, archive=args.archive)
    with args.out.open("x") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
