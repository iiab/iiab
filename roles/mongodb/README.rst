==============
MongoDB README
==============

+-----------------------------------------+---------+--------------+------------------------------------------------------+
| Platform                                | MongoDB | APT suite    | Notes                                                |
+=========================================+=========+==============+======================================================+
| Raspberry Pi OS 13 or any supported     | 5.0     | ``focal``    | APT source and key are removed after installation,   |
| Ubuntu, on an arm64 Raspberry Pi        |         |              | then the 5.0.5 binaries are overwritten in           |
|                                         |         |              | ``/usr/bin``.                                        |
+-----------------------------------------+---------+--------------+------------------------------------------------------+
| Debian 13 and 14 (amd64)                | 9.0     | ``trixie``   |                                                      |
|                                         |         |              |                                                      |
+-----------------------------------------+---------+--------------+------------------------------------------------------+
| Debian 13 and 14 (non-Pi arm64)         | 9.0     | ``noble``    | MongoDB ships no arm64 packages for Debian, so its   |
|                                         |         |              | Ubuntu repository is used.                           |
+-----------------------------------------+---------+--------------+------------------------------------------------------+
| Ubuntu 24.04, Linux Mint 22, Trisquel   | 9.0     | ``noble``    |                                                      |
| 12 (amd64, non-Pi arm64)                |         |              |                                                      |
+-----------------------------------------+---------+--------------+------------------------------------------------------+
| Ubuntu 26.04 and later (amd64, non-Pi   | 9.0     | ``resolute`` |                                                      |
| arm64)                                  |         |              |                                                      |
+-----------------------------------------+---------+--------------+------------------------------------------------------+

New installs of Debian 13 on amd64 use MongoDB version 9 from apt suite trixie; code change might be needed for Debian 14.

New installs on Ubuntu 24.04 and derivatives plus Debian 13 arm64 use version 9 based on mongodb's noble.

New installs on Ubuntu 26.04+ and derivatives plus Debian 14 arm64 use version 9 based on mongodb's resolute.

New installs on RasPiOS 13 or any Ubuntu version on arm64 rpi hardware use version 5 based on mongodb's focal
with an overlay rolling the installed deb files back to version 5.0.5.  MongoDB 9 requires an ARMv8.2-A CPU
(Raspberry Pi 5 or newer).  On compatible hardware, add ``rpi_arm_version: "9.0"`` to
`local_vars.yml <https://wiki.iiab.io/go/FAQ#What_is_local_vars.yml_and_how_do_I_customize_it?>`__; this path
is currently untested.  Keep Raspberry Pi 4 and older on the 5.0.5 overlay.

Older mongodb installs using version 5.0 or 6.0 are blocked from being upgraded due to needing staged upgrades
from the current versions.  The code will actively detect if version 5.0 or 6.0 deb packages are installed and 
will always override ``--reinstall`` to protect current data.  Staged upgrades might come in the future.

On all versions mongodb is not enabled in systemd, the service is started via sugarizer's unit file via ``Requires=``

::

   % apt depends libssl1.1
   libssl1.1
     Depends: libc6 (>= 2.25)
    |Depends: debconf (>= 0.5)
     Depends: <debconf-2.0>
       cdebconf
       debconf
     Breaks: isync (<< 1.3.0-2)
     Breaks: lighttpd (<< 1.4.49-2)
     Breaks: <python-boto> (<< 2.44.0-1.1)
     Breaks: <python-httplib2> (<< 0.11.3-1)
     Breaks: <python-imaplib2> (<< 2.57-5)
     Breaks: <python3-boto> (<< 2.44.0-1.1)
     Breaks: python3-imaplib2 (<< 2.57-5)

::

   % apt rdepends libssl1.1
   libssl1.1
   Reverse Depends:
     Depends: mongodb-org-mongos (>= 1.1.1)
     Depends: mongodb-org-shell (>= 1.1.1)
     Depends: mongodb-org-server (>= 1.1.1)
