"""SQLite persistence.

This package owns the *connection* and the *schema*. It does not know what a
task or a project is — that knowledge belongs to `stc.repositories`.

Nothing outside `stc.repositories` and `stc.services.backup_service` may import
this package. In particular, ad-hoc SQL anywhere else in the codebase is a
defect: every query lives in a repository method.
"""
