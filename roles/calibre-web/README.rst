.. |ss| raw:: html

   <strike>

.. |se| raw:: html

   </strike>

.. |nbsp| unicode:: 0xA0
   :trim:

==================
Calibre-Web README
==================

This Ansible role installs
`Calibre-Web <https://github.com/janeczku/calibre-web#readme>`_ as a modern
client-server alternative to Calibre, for your
`Internet-in-a-Box (IIAB) <https://internet-in-a-box.org>`_.

Calibre-Web provides a clean web interface for students to browse, read and
download e-books using a
`Calibre-compatible database <https://manual.calibre-ebook.com/db_api.html>`_.

Teachers upload e-books, adjust e-book metadata, and create custom "bookshelf"
collections — to help students build the best local community library!

**NEW AS OF JANUARY 2024:** `IIAB's experimental new version of Calibre-Web <https://github.com/iiab/calibre-web/wiki>`_
**also lets you add YouTube and Vimeo videos (and local videos, e.g. from
teachers' phones) to expand your indigenous/local/family learning library!**

In this document, a **library** means a Calibre-Web library folder containing
``metadata.db`` and its books or videos. It does not mean IIAB's main
``/library`` filesystem or the device used to boot IIAB.

.. image:: https://www.yankodesign.com/images/design_news/2019/05/221758/luo_beetle_library_8.jpg

🍒 GURU TIPS 🍒

* Calibre-Web takes advantage of Calibre's own `/usr/bin/ebook-convert
  <https://manual.calibre-ebook.com/generated/en/ebook-convert.html>`_ program
  if that's installed — so consider also installing
  `Calibre <https://calibre-ebook.com/whats-new>`_ during your IIAB
  installation — *if you tolerate the weighty ~1 GB (of graphical OS libraries)
  that Calibre mandates!*

* If you choose to also install Calibre (e.g. by running
  ``sudo apt install calibre``) then you'll get useful e-book
  importing/organizing tools like
  `/usr/bin/calibredb <https://manual.calibre-ebook.com/generated/en/calibredb.html>`_.

Install It
----------

Install Calibre-Web by setting these 2 variables in
`/etc/iiab/local_vars.yml <https://wiki.iiab.io/go/FAQ#What_is_local_vars.yml_and_how_do_I_customize_it%3F>`_::

  calibreweb_install: True
  calibreweb_enabled: True

Then install IIAB (`download.iiab.io <https://download.iiab.io>`_).  Or if
IIAB's already installed, run::

  cd /opt/iiab/iiab
  sudo ./runrole calibre-web

NOTE: Calibre-Web's Ansible role (playbook) in
`/opt/iiab/iiab/roles <https://github.com/iiab/iiab/tree/master/roles>`_ is
``calibre-web`` which contains a hyphen — *whereas its Ansible variables*
``calibreweb_*`` *do NOT contain a hyphen!*

Using It
--------

Try Calibre-Web on your own IIAB by browsing to http://box/books (or
http://box.lan/books).

*Students* access it without a password (to read and download books).

*Teachers* add and arrange books using an administrative account, by clicking
**Guest** then logging in with::

  Username: Admin
  Password: changeme

🍒 GURU TIPS 🍒

* If Calibre-Web's configuration file (app.db) goes missing, the administrative
  account will revert to::

    Username: admin
    Password: admin123

* If you lose your password, you can change it with the
  ``-s [username]:[newpassword]`` command-line option:
  https://github.com/janeczku/calibre-web/wiki/FAQ#what-do-i-do-if-i-lose-my-admin-password

Configuration
-------------

To configure Calibre-Web browse to http://box/books then click **Guest** to log
in as user **Admin** (default passwords above!)

Then click the leftmost **Admin** button to administer — considering all 3
**Configuration** buttons further below.

These critical settings are stored in::

  /library/calibre-web/config/app.db

Whereas your e-book metadata is stored in a Calibre-style database::

  /library/calibre-web/metadata.db

Videos' metadata is stored in database::

  /library/calibre-web/xklb-metadata.db

See also::

  /library/calibre-web/metadata_db_prefs_backup.json

Calibre-Web's metadata and configuration folder is fixed at
``{{ content_base }}/calibre-web`` (``/library/calibre-web`` by default), so
``calibreweb_home`` and ``calibreweb_config`` are not ``local_vars.yml``
settings. To serve books from another folder, select it in Calibre-Web and add
it to ``calibreweb_extra_library_paths`` if needed.

Calibre-Web runs as an unprivileged ``calibreweb`` user. On PRoot (e.g.
Android), pdsm starts it as ``root`` instead because PRoot has no systemd
sandbox. If you later change **Location of Calibre Database** to another folder
inside ``/library``, make ``calibreweb`` its owner first (this works without
Internet too)::

  sudo chown -R calibreweb: /library/mybooks

For a folder elsewhere, run the role again so the service is allowed to write
to it. This requires an Internet connection; without one, Calibre-Web stays
stopped::

  cd /opt/iiab/iiab
  sudo ./runrole --reinstall calibre-web

If the new folder is not already owned by ``calibreweb``, add it to
``calibreweb_extra_library_paths`` in ``/etc/iiab/local_vars.yml`` first,
as a list, e.g. ``calibreweb_extra_library_paths: ['/media/usb0/books']`` —
the role recursively changes the owner of the folders listed there, so list
only trusted library folders. A library in another user's home folder should
be moved to ``/library``, because ``calibreweb`` cannot enter it unless each
parent folder allows access.

When upgrading from an older Calibre-Web that ran as root, a library folder
other than ``/library/calibre-web`` that is still owned by root is not taken
over automatically: the role does not recursively change ownership of paths
selected in Calibre-Web. If uploads to it fail (e.g.
``attempt to write a readonly database``), either change its ownership to
``calibreweb`` or add it to
``calibreweb_extra_library_paths`` and run the role again. The default library
``/library/calibre-web`` is updated automatically.

On a USB disk, use a subfolder such as ``/media/usb0/calibreweb`` (or
``/media/usb0/books``) to keep Calibre-Web's files separate from Upload2USB's
``UPLOADS.*`` folders and from the rest of the drive. The role stops with an
error if the library is at the root of a USB mount, or if it contains an OS or
IIAB root (``etc/shadow``, ``timeshift/snapshots``, ``www/html/upload2usb`` or
``library/www/html/upload2usb``). ``iiab-update`` performs this check first and
stops with instructions while Calibre-Web continues running. Follow those
instructions, then run ``sudo iiab-update`` again. If you ran the role yourself
and this error stopped Calibre-Web, move the library (``metadata.db`` and its
book folders) into a
subfolder such as ``/media/usb0/calibreweb``, start it with
``sudo systemctl start calibre-web``, and select that folder in Calibre-Web.
Then add it to ``calibreweb_extra_library_paths`` in
``/etc/iiab/local_vars.yml``::

  calibreweb_extra_library_paths: ['/media/usb0/calibreweb']

and run ``./runrole calibre-web`` from ``/opt/iiab/iiab`` without
``--reinstall``. The role gives
``calibreweb`` ownership of the folders listed there, so no separate ``chown``
is needed. On FAT, exFAT, or NTFS, it skips ownership changes; mount options
determine access.

For a drive that will be moved between systems, prefer exFAT, FAT32, or NTFS:
IIAB mounts them with ``umask=0000``, so any local user can read and write
without ownership being stored on the drive. With
``usb_lib_writable_sticks`` enabled, native Linux drives are also made
world-writable after mounting (the mount root is updated immediately and the
rest recursively in the background), and Calibre-Web creates world-writable
media files, so the drive stays usable on another system once the background
update finishes.

Before unmounting a drive that holds a Calibre-Web library, run
``sudo systemctl stop calibre-web``. Otherwise ``umount`` appears to succeed, but
the drive stays mounted inside Calibre-Web's sandbox. Once the drive is mounted
again, run ``sudo systemctl start calibre-web``.

Finally, take note of Calibre-Web's
`FAQ <https://github.com/janeczku/calibre-web/wiki/FAQ>`_ and official docs on
its
`Runtime Configuration Options <https://github.com/janeczku/calibre-web/wiki/Configuration>`_
and
`Command Line Interface <https://github.com/janeczku/calibre-web/wiki/Command-Line-Interface>`_.

Backend
-------

You can manage the backend Calibre-Web server with systemd commands like::

  systemctl status calibre-web
  systemctl stop calibre-web
  systemctl restart calibre-web

Run those systemd commands
`as root <https://unix.stackexchange.com/questions/3063/how-do-i-run-a-command-as-the-system-administrator-root>`_.

Calibre-Web's key and certificate settings and ports below 1024 require root
access that the ``calibreweb`` user does not have. Configure them in NGINX
instead (IIAB's NGINX serves plain HTTP on port 80 by default).

``lb``, ``yt-dlp``, and ``deno`` execute code from Calibre-Web's virtual
environment, which the service user can modify. Avoid running them with
``sudo``. Run them as ``calibreweb`` instead, or use ``sudo iiab-update`` to
upgrade them. For example::

  sudo -u calibreweb yt-dlp --version

View errors and warnings with::

  journalctl -u calibre-web

Calibre-Web's own logs are in ``/var/log/calibre-web/calibre-web.log`` and
``/var/log/calibre-web/xklb.log``.

Log verbosity level can be
`adjusted <https://github.com/janeczku/calibre-web/wiki/Configuration#logfile-configuration>`_
within Calibre-Web's **Configuration > Basic Configuration > Logfile
Configuration**.

Finally, http://box/live/stats (Calibre-Web's **About** page) can be a very
useful list of ~42 `Calibre-Web dependencies <https://github.com/janeczku/calibre-web/wiki/Dependencies-in-Calibre-Web-Linux-and-Windows>`_
(mostly Python packages, and the version number of each that's installed).

Back Up Everything
------------------

Please back up the entire folder ``/library/calibre-web`` before upgrading —
as it contains your Calibre-Web content **and** configuration settings!

Upgrading
---------

Please see our `new/automated upgrade technique (iiab-update) <https://github.com/iiab/calibre-web/wiki#upgrading>`_
introduced in July 2024.

But first: back up your content **and** configuration settings, as outlined
above!

If an older ``/etc/iiab/local_vars.yml`` sets ``calibreweb_home`` or
``calibreweb_config`` to another path, the role stops before changing
anything. Move that folder to ``{{ content_base }}/calibre-web`` and remove
those settings before running the role again.

During a normal ``iiab-update``, IIAB reruns the ``usb_lib`` role whenever it
is installed, whether or not a Calibre-Web library is stored on removable USB
storage. This brings USB mount fixes to existing boxes, including a
Calibre-Web library in a subfolder such as ``/media/usb0/calibreweb``. It is
independent of where IIAB's main ``/library`` filesystem is stored or which
device boots IIAB. Calibre-Web's role installs the hook that restarts
Calibre-Web whenever the USB drive containing one of its library folders is
plugged in again.

**Conversely if you're sure you want to fully reset your Calibre-Web settings,
and remove all existing e-book/video/media metadata — then move your
/library/calibre-web/config/app.db, /library/calibre-web/metadata.db and
/library/calibre-web/xklb-metadata.db out of the way.**

RECAP: Either way, "reinstalling" Calibre-Web automatically installs the latest
version — so long as your Internet-in-a-Box (IIAB) is online.  Most people
should stick with the new ``iiab-update`` technique above.  However if you must
use the older/manual approach, you would need to run, as root::

  cd /opt/iiab/iiab
  ./runrole --reinstall calibre-web

(That keeps the installed version of ``library``, which downloads the videos.
``iiab-update`` upgrades it too, and so does ``iiab-update -f``.)

Or, if there's a need to try updating Calibre-Web's code alone::

  cd /usr/local/calibre-web-py3
  git pull

Finally, this much older way is *no longer recommended*::

  cd /opt/iiab/iiab
  ./iiab-install --reinstall    # OR: ./iiab-configure

Known Issues
------------

* |ss| Trying to access an empty public bookshelf causes a system error. |se| |nbsp|  Appears fixed as of 2018-09-12: `janeczku/calibre-web#620 <https://github.com/janeczku/calibre-web/issues/620>`_

* |ss| As of August 2018, it's sometimes impossible to set the language of an
  e-book: `#1040 <https://github.com/iiab/iiab/issues/1040>`_, `janeczku/calibre-web#593 <https://github.com/janeczku/calibre-web/issues/593>`_ |se| |nbsp|  Appears fixed as of 2018-09-12: `janeczku/calibre-web#620 <https://github.com/janeczku/calibre-web/issues/620>`_

* |ss| As of August 2018, Calibre-Web doesn't yet include Calibre's e-book
  conversion functionality (e.g. Calibre 3.27.1 [released 2018-07-06] allows
  teachers to convert between PDF, EPUB, TXT etc — to permit reading on a
  wider array client devices and client software). |se| |nbsp|  Fixed by
  `janeczku/calibre-web#609 <https://github.com/janeczku/calibre-web/issues/609>`_
  in early September 2018.

* |ss| This new Calibre-Web feature (which depends on Calibre's ebook-converter 
  program) needs to be manually configured as of 2018-09-12:
  `janeczku/calibre-web#624 <https://github.com/janeczku/calibre-web/issues/624>`_
  |se| |nbsp|  Fixed by `#1127 <https://github.com/iiab/iiab/pull/1127>`_ on 2018-09-12.

  To manually enable the converting of e-books (automated above, should no
  longer be necessary!) log in to http://box/books as Admin/changeme (etc) then
  click Admin -> Basic Configuration -> External binaries.  Then change these
  2 settings:

  * Change radio button "No converter" to "Use calibre's ebook converter"
  * In textfield "Path to convertertool" type in: ``/usr/bin/ebook-convert``
  
  Then:
  
  * Submit
  * Verify that "ebook-convert" appears on Calibre-Web's "About" page at http://box/books/stats
  * Test it by clicking any e-book -> Edit metadata -> Convert book format

* |ss| http://192.168.0.x:8083 does not work, as a result of `iptables <https://github.com/iiab/iiab/blob/master/roles/network/templates/gateway/iiab-gen-iptables#L93>`_,
  even when ``services_externally_visible: true``.  This is fixable, but perhaps
  it's not a priority, as URL's like {http://192.168.0.x/books,
  http://10.8.0.x/books, http://127.0.0.1/books and http://box/books} all work. |se| |nbsp|  Marked as "wontfix" on 2018-09-12: `#1050 <https://github.com/iiab/iiab/issues/1050>`_

* |ss| Calibre-Web does not currently use version numbers, so glitches may
  occasionally arise, when upstream developers change its master branch without
  warning. |se|
  
* |ss| Imagemagick policy prevents generating thumbnails for PDF's during upload: `#1530 <https://github.com/iiab/iiab/issues/1530>`_ `janeczku/calibre-web#827 <https://github.com/janeczku/calibre-web/issues/827>`_ |se|

* |ss| Upload of not supported file formats gives no feedback to the user: `janeczku/calibre-web#828 <https://github.com/janeczku/calibre-web/issues/828>`_ |se| |nbsp|  Fixed by `361a124 <https://github.com/janeczku/calibre-web/commit/361a1243d732116e6f520fabbaae017068b86037>`_ on 2019-02-27.

* *Please report serious issues here:*
  https://github.com/iiab/calibre-web/issues
