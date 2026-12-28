# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the development Windows HIP extension; an external worker is required."""
from build_linux_hip import main

if __name__ == '__main__':
    main(target='windows-x64')
