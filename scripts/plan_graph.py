"""Derive gate prerequisites from canonical ticket closures, not gate numbering."""
def gate_edges(gates):
    raw={(a['id'],b['id']) for a in gates for b in gates
      if a['id']!=b['id'] and set(a['control_tickets'])<=set(b['closure'])
      and not set(b['control_tickets'])<=set(a['closure'])}
    return sorted((a,b) for a,b in raw
      if not any((a,c) in raw and (c,b) in raw for c in {g['id'] for g in gates}-{a,b}))
