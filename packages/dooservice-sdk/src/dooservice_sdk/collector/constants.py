"""How often the collector looks, how long it waits for a thing to settle, and when it stops."""

#: Nothing made less than this long ago is taken: it may still be being made.
MINIMUM_AGE_SECONDS = 60 * 60
#: One round a day, in the server's maintenance window: asked again within it, it does nothing.
ROUND_SECONDS = 20 * 60 * 60
#: A round that would take away more than this share of the server's environments stops:
#: that many leftovers at once is a mistake in what was asked, not what was left.
HALT_SHARE = 0.5
#: Below this many, a round never stops for the share: a server with two environments
#: that lost one is not a mistake.
HALT_MINIMUM = 3

#: What makes a folder inside a project an environment the platform made: nothing without
#: it is ever taken, so a project's keys and whatever somebody keeps there stay.
ENVIRONMENT_MARKER = "config/odoo.conf"

#: Where the collector remembers when it last ran, under the data directory.
STATE_FILE = "collector/state.json"

#: The names it reads as ours, each followed by the first eight hex of an environment id.
DATABASE_PREFIX = "db_"
ROLE_PREFIX = "usr_"
FORMER_ROLE_PREFIX = "ro_"
VERIFY_PREFIX = "verify_"
VOLUME_PREFIX = "odoo_data_"
SHORT_ID_LENGTH = 8
#: The characters an environment id's short is written with.
HEX_DIGITS = frozenset("0123456789abcdef")

#: Why a round stopped before taking anything.
HALT_BUSY = "busy"
HALT_TOO_MANY = "too_many"
