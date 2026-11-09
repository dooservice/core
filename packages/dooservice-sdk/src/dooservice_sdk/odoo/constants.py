"""The Odoo shell an agent of AI reads and changes an environment through: its limits and
the fixed programs it runs. No program comes from the request, only the values it reads."""

from __future__ import annotations

from dooservice_protocol import OdooOperation

#: What starts the one line of the shell's output that carries the answer.
MARK = "<<dooservice-answer>>"
#: How long one shell call may take before it is cut off.
TIMEOUT_SECONDS = 180
#: The most records one call reads.
MAX_ROWS = 500
#: The largest answer sent back over the bus.
MAX_ANSWER_BYTES = 900_000
#: The lines of Odoo's output kept when the shell never answered.
LOG_TAIL = 30
#: The longest reason a failure carries to the person.
MAX_REASON = 300

#: Fed to `odoo shell`: it acts as the admin user, runs the operation's program on the
#: request, commits only when asked and prints one marked line with the answer or the error.
SCRIPT = f"""
import json, os
request = json.loads(os.environ['DOOSERVICE_REQUEST'])
answer = {{}}
try:
    env = env(user=env.ref('base.user_admin').id, su=False)
    exec(compile(os.environ['DOOSERVICE_PROGRAM'], 'dooservice-query', 'exec'))
    if request.get('commit'):
        env.cr.commit()
    else:
        env.cr.rollback()
    print({MARK!r} + json.dumps({{'ok': True, 'answer': answer}}, default=str))
except Exception as failure:
    env.cr.rollback()
    print({MARK!r} + json.dumps({{'ok': False, 'error': f'{{type(failure).__name__}}: {{failure}}'}}))
"""

#: The models installed, filtered by name when the request searches.
MODELS = """
domain = [('transient', '=', False)]
if request['search']:
    domain += ['|', ('model', 'ilike', request['search']), ('name', 'ilike', request['search'])]
answer['count'] = env['ir.model'].search_count(domain)
answer['models'] = env['ir.model'].search_read(
    domain, ['model', 'name'], limit=request['limit'], offset=request['offset'], order='model'
)
"""
#: A model's fields, all of them or those named.
FIELDS = """
described = env[request['model']].fields_get(
    attributes=['string', 'type', 'relation', 'required', 'readonly', 'store', 'selection', 'help']
)
names = request['fields'] or list(described)
answer['fields'] = {name: described[name] for name in names if name in described}
"""
#: How many records a domain matches, and the ones of this page.
SEARCH_READ = """
model = env[request['model']]
answer['count'] = model.search_count(request['domain'])
records = model.search(
    request['domain'], limit=request['limit'], offset=request['offset'], order=request['order'] or None
)
answer['records'] = records.read(request['fields'] or ['display_name'])
"""
#: A public method of a model or of some of its records; a recordset answers as its ids.
CALL = """
target = env[request['model']]
if request['ids']:
    target = target.browse(request['ids'])
result = getattr(target, request['method'])(*request['args'], **request['kwargs'])
if hasattr(result, '_name') and hasattr(result, 'ids'):
    result = {'model': result._name, 'ids': result.ids}
answer['result'] = result
"""

PROGRAMS = {
    OdooOperation.MODELS: MODELS,
    OdooOperation.FIELDS: FIELDS,
    OdooOperation.SEARCH_READ: SEARCH_READ,
    OdooOperation.CALL: CALL,
}
