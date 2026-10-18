"""Programs run inside an Odoo container, next to the filestore they act on.

They are copied next to a backup and run with the container's own Python, from 3.9 on,
so they import nothing of this package and nothing outside the standard library.
"""
