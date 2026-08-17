"""Windows integration.

Everything that touches the operating system lives here, and nothing here is
reachable except through :class:`stc.services.system_service.SystemService`.
That single funnel is what makes the boundary auditable: to answer "what can
STC do to my machine?", read this package and its service.

Hard rules for this package:

* **No shell.** Processes are started with argument lists through the Win32
  API or ``os.startfile``. ``shell=True`` never appears, so a target containing
  ``&& del`` is inert text rather than a second command.
* **No arbitrary execution.** There is no "run this command" function, and none
  may be added. The vocabulary has no action that would call one.
* **Allow-lists, not free text.** Applications resolve through the scanned
  application index or a user-registered resource. A path invented by the local
  model resolves to nothing.
* **Import-safe off Windows.** Modules import cleanly on any platform so tests
  and static analysis run anywhere; the calls themselves fail with a clear
  error instead of an ``ImportError`` at startup.
"""
