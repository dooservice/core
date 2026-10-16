"""How often the collector looks, how long it waits for a thing to settle, and when it stops."""

#: Nothing made less than this long ago is taken: it may still be being made.
MINIMUM_AGE_SECONDS = 60 * 60
#: A whole round, every this often; asked sooner, the round does nothing.
ROUND_SECONDS = 6 * 60 * 60
#: Certificates are let go once a day, in the maintenance window, since the proxy restarts.
CERTIFICATES_ROUND_SECONDS = 20 * 60 * 60
#: A round that would take away more than this share of the server's environments stops:
#: that many leftovers at once is a mistake in what was asked, not what was left.
HALT_SHARE = 0.5
#: Below this many, a round never stops for the share: a server with two environments
#: that lost one is not a mistake.
HALT_MINIMUM = 3

#: Where the collector remembers when it last ran, under the data directory.
STATE_FILE = "collector/state.json"

#: The names it reads as ours, each followed by the first eight hex of an environment id.
DATABASE_PREFIX = "db_"
ROLE_PREFIX = "usr_"
FORMER_ROLE_PREFIX = "ro_"
VERIFY_PREFIX = "verify_"
VOLUME_PREFIX = "odoo_data_"
SHORT_ID_LENGTH = 8

#: Why a round stopped before taking anything.
HALT_BUSY = "busy"
HALT_TOO_MANY = "too_many"
