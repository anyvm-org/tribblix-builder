

[![Build](https://github.com/anyvm-org/tribblix-builder/actions/workflows/build.yml/badge.svg)](https://github.com/anyvm-org/tribblix-builder/actions/workflows/build.yml)

Latest: v2.0.8


The image builder for `tribblix`


All the supported releases are here:



| Release | x86_64 |
|---------|---------|
| 0m41.2 | ✅ (rsync,scp,nfs,tar) |
| 0m41.1 | ✅ (rsync,scp,nfs,tar) |
| 0m41 | ✅ (rsync,scp,nfs,tar) |
| 0m40 | ✅ (rsync,scp,nfs,tar) |
| 0m39 | ✅ (rsync,scp,nfs,tar) |

How the images are built:

Each image is built automatically in the
[anyvm-org/tribblix-builder](https://github.com/anyvm-org/tribblix-builder)
repo's GitHub Actions: it downloads the official Tribblix installer
ISO, boots it in QEMU, runs the installation unattended, enables ssh,
pre-installs the packages listed in the conf, and exports the installed
disk as a compressed qcow2 image.

Upstream install media: the official Tribblix ISOs listed on
http://www.tribblix.org/download.html (served from iso.tribblix.org).




How to build:

1. Use the [manual.yml](.github/workflows/manual.yml) to build manually.
   
    Run the workflow manually, you will get a view-only webconsole from the output of the workflow, just open the link in your web browser.
   
    You will also get an interactive VNC connection port from the output, you can connect to the vm by any vnc client.

2. Run the builder locally on your Ubuntu machine.

    Just clone the repo. and run:
    ```bash
    python3 build.py conf/tribblix-0m41.conf
    ```
   
