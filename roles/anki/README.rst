Anki Sync Server & Web UI Role
==============================

This role installs a self-hosted Anki-compatible sync server and a browser web
UI behind IIAB's nginx reverse proxy. The web UI uses the same accounts and
storage as the sync server, so changes made in a browser stay in sync with
Anki desktop and mobile clients.

Usage
-----

Set the following in ``/etc/iiab/local_vars.yml`` before running IIAB:

.. code-block:: yaml

   anki_install: True
   anki_enabled: True
   anki_sync_users:
     - anki:changeme

Open ``http://box/anki/`` in a browser and sign in with any account from
``anki_sync_users``. The web UI supports studying decks, browsing and editing
notes, adding notes, importing/exporting Anki packages, and syncing on demand.

Clients should point their custom sync URL at ``http://box/anki/`` (note the
trailing slash, which Anki requires for subpath reverse proxies). The same URL
serves the browser interface; sync protocol requests under ``/anki/sync/`` and
``/anki/msync/`` are routed to the sync server.

How it works
------------

The Anki sync server keeps an exclusive lock on its collection databases, so
the web UI (``anki-web.service`` on port ``anki_web_port``, default 27702) keeps
a per-user shadow collection under ``anki_web_home`` and synchronizes with the
local sync server using the regular Anki sync protocol.
