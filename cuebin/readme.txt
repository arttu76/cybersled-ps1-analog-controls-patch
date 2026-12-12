Put the CyberSled (USA) disc image (Redump cue/bin set, 48 tracks) in this directory.
The repository does not include the image files. Git ignores every file in this
directory except this readme and checksums.md5.

The file names must be exactly as listed in checksums.md5.

To make sure that the files are correct, run this command in the repository
directory (on Windows, use python instead of python3):

    python3 tools/check_image.py

On Linux you can also run "md5sum -c checksums.md5" in this directory.
