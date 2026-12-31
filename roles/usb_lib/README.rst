==============
usb_lib README
==============

**PLEASE SEE** `"Can teachers display their own content?" <https://wiki.iiab.io/go/FAQ#Can_teachers_display_their_own_content?>`_ **AND** `"Can students upload their own work?" <https://wiki.iiab.io/go/FAQ#Can_students_upload_their_own_work?>`_ **WITHIN https://FAQ.IIAB.IO FOR UP-TO-DATE DOCUMENTATION!**

This role (1) implements functionality similar to LibraryBox, to mount "teacher content" from USB sticks / drives for students, and (2) allows students to upload their work to the teacher's USB stick / drive:

#. Students should have nearly immediate access to "teacher content" (on all inserted USB sticks) by browsing to: http://box/usb
#. Students can also click the "Upload to USB" button on top of this same page (http://box/usb), to upload their work to the teacher's USB stick.  (FYI student uploads appear in folders like ``UPLOADS.YYYY-MM-DD`` within the root of the teacher's USB stick).

As of September 2025, automount is handled by usbmount: (`devmon included with udevil <https://ignorantguru.github.io/udevil/>`_ might be considered in future)

* A script in this role (/etc/usbmount/mount.d/70-usb-library) looks in the root of the mounted USB stick for folder /PUBLIC and if found, creates a symlink of the form /library/www/html/local_content/USBn pointing to /media/usbn/PUBLIC — where n is generally one of {0, 1, 2, 3, 4, 5, 6, 7}.  *RESULT: Only documents within /PUBLIC are browsable by students.*  This option is very useful to **prevent students from copying uploaded homework!**
* If however folder /PUBLIC is not found, the symlink is created to the root of the mounted USB stick.  *RESULT: EVERYTHING on the USB stick is browsable by students — just like with a traditional community bulletin board.*  This option is very useful when students are uploading artwork, photo essays, personal audio recordings and **science projects that are intended to be shared!**

Technical Details:

* USB sticks / drives shared by USB_LIB must be formatted with one of: vfat,
  exfat, ntfs, ext2, ext3, ext4, btrfs, xfs, f2fs, or hfsplus. This applies
  only to removable USB media; IIAB's ``content_base`` (``/library``) must use
  a native Linux filesystem (ext2, ext3, ext4, btrfs, xfs, or f2fs), not FAT,
  exFAT, or NTFS. ``iiab-update`` replaces ``/etc/usbmount/usbmount.conf``, so
  keep a copy of any changes you make to it.

* If your IIAB was built on a Graphical Desktop OS (instead of a headless OS, like Raspberry Pi OS Lite), USB sticks could otherwise be mounted twice, once by usbmount and once by the desktop. The role's udev rule sets ``UDISKS_AUTO=0`` so udisks2 (formerly storaged) and desktops using it do not auto-mount USB filesystems. If your desktop still auto-mounts USB sticks, disable its automount function in order to use the "Upload to USB" functionality, which allows students to upload their work to your USB stick. (A stick that something else has already mounted is skipped by usbmount, so http://box/usb would not show it either.) (`Issue #4066 <https://github.com/iiab/iiab/issues/4066>`_)

  * Before that rule was added, these Graphical Desktop OS's double mounted USB sticks after IIAB was installed (as of August 2025): Ubuntu 24.04, Ubuntu 25.10, Debian 13, Linux Mint 22.2, and Raspberry Pi OS Bookworm. Conversely, Raspberry Pi OS Trixie (with desktop) **TRIES** to avoid double mounting USB sticks.
  * EXAMPLE: To disable Desktop automount within Ubuntu 24.04, 25.10 or Debian 13, install dconf-editor with ``apt install dconf-editor``. Open up dconf-editor from the OS's Applications menu. In the dconf-editor window, navigate through the folders: org → gnome → desktop → media-handling. Set ``automount`` and ``automount-open`` to false. In Linux Mint 22.2, navigate to ``cinnamon`` instead of ``gnome``. 

    * **WARNING:** Using dconf-editor that was opened from the command line may not work. In at least Linux Mint, there are `known syncing issues <https://github.com/iiab/iiab/issues/4066#issuecomment-3238784694>`_ between the application opened by the command line and the one opened by the Applications menu.
  * EXAMPLE: To disable Desktop automount within "Raspberry Pi OS Bookworm (with graphical desktop)", go to File Manager (pcmanfm) → Edit → Preferences → Volume Management, and uncheck "Mount removable media automatically when they are inserted".
  * EXAMPLE: XFCE (e.g. Xubuntu) ignores ``UDISKS_AUTO=0``, but waits a few seconds, so usbmount normally gets there first.  To disable its automount anyway, go to Settings → Removable Drives and Media, and uncheck "Mount removable drives when hot-plugged".

* For USB drives that will be moved between systems, prefer exFAT, FAT32, or
  NTFS. These filesystems do not store Unix ownership, and when
  ``usb_lib_writable_sticks: True`` is set, IIAB mounts them with
  ``umask=0000`` so any local user can read and write.
* On native Linux filesystems, ``chmod -R a+rwX`` also makes private files
  (for example, modes 0600 or 0700) readable and writable by any local user.
  If the stick has no ``/PUBLIC`` folder, it also makes those files available
  for download at http://box/usb. (IIAB refuses Timeshift backup drives, as
  they hold copies of system files.) Keep private files on a different drive, or
  set ``usb_lib_writable_sticks: False`` before installing.
* IIAB does not mount, share, or modify a disk already configured in
  ``/etc/fstab``; the system mounts and manages it itself (for example, a USB
  drive holding ``/home``). IIAB mounts, but does not share or modify, disks
  whose root contains ``etc/shadow`` (another Linux system, including btrfs
  subvolumes ``@`` and ``@rootfs``), ``www/html/upload2usb`` (an IIAB
  ``/library`` disk), or ``library/www/html/upload2usb`` (a whole IIAB
  filesystem layout). This prevents IIAB from making system or IIAB files
  world-writable or exposing them at http://box/usb.
* IIAB generally mounts USB sticks and drives read-write, allowing root to
  read and write them. In March 2021 (`PR #2715 <https://github.com/iiab/iiab/pull/2715>`_),
  Kolibri exports were enabled by giving non-root users read and write access
  to VFAT/FAT32, NTFS, and exFAT USB sticks, using ``umask=0000`` in
  ``/etc/usbmount/usbmount.conf`` to override the ``umask=0022`` default.
  This ``umask=0000`` is also required for students to upload to the
  teacher's VFAT/FAT32, NTFS, and exFAT USB sticks, as introduced in January
  2025 (`PR #3875 <https://github.com/iiab/iiab/pull/3875>`_). For native Linux
  filesystems (ext2, ext3, ext4, btrfs, xfs, and f2fs), which do not support
  ``umask`` mount options, USB_LIB makes the mount root writable immediately
  and runs ``chmod -R a+rwX`` in the background on every mount when
  ``usb_lib_writable_sticks: True`` is set. This keeps the drive usable after
  it is moved to another system without delaying the mount. If you prefer to
  restore usbmount's default, set ``usb_lib_writable_sticks: False`` in
  `/etc/iiab/local_vars.yml <http://FAQ.IIAB.IO/#What_is_local_vars.yml_and_how_do_I_customize_it%3F>`_ before installing IIAB, so you do not need to run:
  ``cd /opt/iiab/iiab ; ./runrole --reinstall usb_lib``

* Official `usbmount 0.0.22 (2011-08-08) <https://github.com/rbrito/usbmount/tags>`_ documentation:

  * https://github.com/hfuchs/usbmount/blob/master/README (2010-08-11)
  * https://github.com/rbrito/usbmount/blob/master/README.md (2018-08-10)
  * https://github.com/rbrito/usbmount/blob/master/usbmount.conf (2010-04-25)

* Dev Notes at the top of: https://github.com/iiab/iiab/blob/master/roles/usb_lib/tasks/install.yml

  * January 2025 work to improve automount reliability during boot: `PR #3916 <https://github.com/iiab/iiab/pull/3916>`_
